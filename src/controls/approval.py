"""Approval control: store a proposal, decide on it, and create at most one ticket for it.

Each decision and its audit record share one transaction. The ticket system is called
outside any transaction, with the run ID as idempotency key.
"""
import json
from datetime import datetime

from fastapi import HTTPException

from src import config, db
from src.controls import audit
from src.controls.check_approval import ApprovalRefused, check_approval
from src.controls.check_permission import check_ticket_create
from src.controls.check_ticket_args import check_ticket_args
from src.controls.identity import User
from src.controls.rejection import ControlRejected
from src.resilience import switches
from src.resilience.retry import call_with_retry
from src.resilience.time_limit import TimeLimitExceeded, call_with_time_limit
from src.tickets import system
from src.tracing import runs


class TicketCreationOff(HTTPException):
    """The kill switch is on. The run is not changed, so a lead can approve it later."""
    def __init__(self):
        super().__init__(503, 'Ticket creation is switched off. The run was not changed; try again later.')


def store_proposal(run_id, user, proposal, source_chunk_ids):
    """Save a checked proposal. It waits in the database, so it survives a restart."""
    with db.connect() as conn:
        runs.set_status(conn, run_id, 'waiting_approval', proposal=proposal, source_chunk_ids=source_chunk_ids)
        conn.execute('INSERT INTO approvals(run_id,requested_by,requested_at) VALUES(?,?,?)', (run_id, user.username, db.utcnow()))
        audit.write(conn, 'proposal_created', user.username, user.tenant_id, run_id, proposal=proposal)


def store_rejection(run_id, user, rejection: ControlRejected):
    """Close a run that a control blocked. This is the only way a control ends a run."""
    with runs.activate(runs.resume_run(run_id)):
        runs.record('guardrail', rejection.control, 'blocked by a ticket control', error=rejection.reason)
    with db.connect() as conn:
        _save_rejection(conn, run_id, user.username, user.tenant_id, rejection)


def _save_rejection(conn, run_id, actor, tenant_id, rejection):
    runs.set_status(conn, run_id, 'rejected', rejection.reason)
    _audit_block(conn, run_id, actor, tenant_id, rejection)


def _audit_block(conn, run_id, actor, tenant_id, rejection):
    detail = {'control': rejection.control, 'reason': rejection.reason, 'message': rejection.message}
    if rejection.proposal:
        detail['proposal'] = rejection.proposal
    audit.write(conn, 'proposal_blocked' if rejection.proposal else 'request_blocked', actor, tenant_id, run_id, **detail)


def reject(run, approver):
    _check_approver(run, approver, 'reject')
    with db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        changed = conn.execute("""UPDATE agent_runs SET status='rejected', reason='rejected_by_approver', finished_at=?
                                  WHERE id=? AND status='waiting_approval' AND id IN (SELECT run_id FROM approvals)""",
                               (db.utcnow(), run['id'])).rowcount
        if not changed:
            raise HTTPException(409, 'This run is not waiting for approval')
        waited = _save_decision(conn, run['id'], approver, 'rejected')
        audit.write(conn, 'rejected', approver.username, run['tenant_id'], run['id'])
    with runs.activate(runs.resume_run(run['id'])):
        runs.record('approval', 'reject', 'rejected', latency_ms=waited)


def approve(run, approver):
    """Approve a waiting run and create its ticket. Safe to repeat: a run never gets a second ticket."""
    _check_approver(run, approver, 'approve')
    try:
        claim = _claim(run, approver)
    except TicketCreationOff as exc:
        with db.connect() as conn:
            audit.write(conn, 'approval_refused', approver.username, run['tenant_id'], run['id'], action='approve', message=exc.detail)
        raise
    if claim is None:
        return
    proposal, waited = claim
    ticket_id = error = None
    with runs.activate(runs.resume_run(run['id'])):
        if waited is not None:
            runs.record('approval', 'approve', 'approved', latency_ms=waited)
        try:
            ticket_id = call_with_retry(lambda: _request_ticket(run, proposal), _is_unreachable)
        except Exception as exc:
            # Whatever went wrong, the ticket may exist. Report it as unconfirmed, never as done.
            ticket_id, error = None, getattr(exc, 'code', type(exc).__name__)
    with db.connect() as conn:
        if ticket_id:
            runs.set_status(conn, run['id'], 'completed')
            conn.execute('UPDATE approvals SET ticket_id=? WHERE run_id=?', (ticket_id, run['id']))
            audit.write(conn, 'ticket_created', approver.username, run['tenant_id'], run['id'], ticket_id=ticket_id, **proposal)
        else:
            runs.set_status(conn, run['id'], 'escalated', 'ticket_error')
            audit.write(conn, 'ticket_failed', approver.username, run['tenant_id'], run['id'], error=error)


def _request_ticket(run, proposal):
    """One attempt. Every attempt for a run uses the run ID as key, so a late or lost ticket is found again."""
    with runs.step('tool', 'ticket_system') as step:
        step.summary = 'no ticket ID received'
        try:
            ticket_id = call_with_time_limit(lambda: system.create_ticket(
                run['id'], tenant_id=run['tenant_id'], requested_by=run['username'], **proposal), config.TICKET_TIMEOUT_S)
        except TimeLimitExceeded:
            raise system.TicketError('timeout') from None
        if not isinstance(ticket_id, str) or not ticket_id.strip():
            raise system.TicketError('no_ticket_id')
        step.summary = 'ticket ID received'
        return ticket_id


def _is_unreachable(exc):
    return isinstance(exc, system.TicketError) and exc.code == 'ticket_system_unavailable'


def _claim(run, approver):
    """Take the run for ticket creation. Return its proposal and waiting time, or None if a ticket already exists."""
    blocked = None
    with db.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        before, reason = conn.execute('SELECT status, reason FROM agent_runs WHERE id=?', (run['id'],)).fetchone()
        if (before == 'waiting_approval' or reason == 'ticket_error') and not switches.ticket_creation_enabled():
            raise TicketCreationOff()
        # Only one request can move the run to 'running', so only one calls the ticket system.
        claimed = conn.execute("""UPDATE agent_runs SET status='running', reason=NULL, finished_at=NULL
                                  WHERE id=? AND id IN (SELECT run_id FROM approvals)
                                  AND (status='waiting_approval' OR (status='escalated' AND reason='ticket_error'))""",
                               (run['id'],)).rowcount
        if not claimed:
            if before == 'completed' and conn.execute('SELECT ticket_id FROM approvals WHERE run_id=?', (run['id'],)).fetchone():
                return None
            raise HTTPException(409, 'A ticket is being created for this run' if before == 'running' else 'This run is not waiting for approval')
        proposal = json.loads(conn.execute('SELECT proposal FROM agent_runs WHERE id=?', (run['id'],)).fetchone()['proposal'])
        requester = User(**dict(conn.execute('SELECT username, tenant_id, role FROM users WHERE username=?', (run['username'],)).fetchone()))
        try:
            check_ticket_create(requester)
            check_ticket_args(run['tenant_id'], proposal)
        except ControlRejected as exc:
            blocked = exc
            if before == 'waiting_approval':
                _save_rejection(conn, run['id'], approver.username, run['tenant_id'], exc)
            else:
                # An earlier attempt may have created the ticket, so the result stays unconfirmed.
                runs.set_status(conn, run['id'], 'escalated', 'ticket_error')
                _audit_block(conn, run['id'], approver.username, run['tenant_id'], exc)
        else:
            waited = _save_decision(conn, run['id'], approver, 'approved')
            audit.write(conn, 'approved', approver.username, run['tenant_id'], run['id'])
    if blocked:
        with runs.activate(runs.resume_run(run['id'])):
            runs.record('guardrail', blocked.control, 'blocked by a ticket control', error=blocked.reason)
        raise HTTPException(409, blocked.message)
    return proposal, waited


def _check_approver(run, approver, action):
    try:
        check_approval(approver, run)
    except ApprovalRefused as exc:
        with db.connect() as conn:
            audit.write(conn, 'approval_refused', approver.username, run['tenant_id'], run['id'], action=action, message=exc.detail)
        raise


def _save_decision(conn, run_id, approver, decision):
    """Save the first decision and return how long the proposal waited in ms, or None for a repeated approval."""
    row = conn.execute('SELECT requested_at, decided_at FROM approvals WHERE run_id=?', (run_id,)).fetchone()
    if row['decided_at']:
        return None
    now = db.utcnow()
    conn.execute('UPDATE approvals SET decision=?, decided_by=?, decided_at=? WHERE run_id=?', (decision, approver.username, now, run_id))
    return (datetime.fromisoformat(now) - datetime.fromisoformat(row['requested_at'])).total_seconds() * 1000


def recover_interrupted():
    """At startup, mark approved runs without a saved ticket ID as unconfirmed, so a lead can approve again."""
    with db.connect() as conn:
        rows = conn.execute("""SELECT r.id, r.tenant_id FROM agent_runs r JOIN approvals a ON a.run_id=r.id
                               WHERE r.status='running' AND a.decision='approved'""").fetchall()
        for row in rows:
            runs.set_status(conn, row['id'], 'escalated', 'ticket_error')
            audit.write(conn, 'ticket_failed', 'system', row['tenant_id'], row['id'], error='interrupted')


def get_approval(run_id):
    with db.connect() as conn:
        row = conn.execute('SELECT requested_at, decision, decided_by, decided_at, ticket_id FROM approvals WHERE run_id=?', (run_id,)).fetchone()
    return dict(row) if row else None
