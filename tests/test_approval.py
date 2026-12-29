"""Approving and rejecting proposals: who, once, and only with a confirmed ticket."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from src import db, main
from src.controls import approval, audit, ticket_policy
from src.controls.check_approval import ApprovalRefused, check_approval
from src.controls.identity import User
from src.tickets import system
from src.tracing import runs
from tests.conftest import TICKET, reply, rows
from tests.test_app import upload

REAL_CREATE = system.create_ticket


def act(client, run, action='approve'):
    return client.post(f"/api/agent/runs/{run['id']}/{action}")


def state(client, run):
    current = client.get(f"/api/agent/runs/{run['id']}").json()
    return current['status'], current['reason']


def waiting(client):
    return client.get('/api/agent/runs', params={'status':'waiting_approval'}).json()


def tickets():
    return rows('SELECT * FROM tickets')


# --- the approval list

def test_lead_sees_who_asked_what_and_why(login, propose):
    document = upload(login('alice'), title='Remote Work Policy').json()['id']
    run = propose(search=True)
    [entry] = waiting(login('dave'))
    assert (entry['id'], entry['username'], entry['proposal'], entry['ticket_id']) == (run['id'], 'alice', TICKET, None)
    assert entry['approval']['requested_at'] and entry['approval']['decision'] is None
    assert [d['id'] for d in entry['documents']] == [document] and entry['sources_missing'] is False


def test_deleted_source_is_reported_and_never_replaced(login, propose):
    alice = login('alice')
    document = upload(alice, title='Remote Work Policy').json()['id']
    propose(search=True)
    alice.delete(f'/api/documents/{document}')
    # SQLite gives the new passage the ID of the deleted one.
    upload(alice, title='Unrelated')
    [entry] = waiting(login('dave'))
    assert entry['documents'] == [] and entry['sources_missing'] is True


def test_list_is_scoped(login, propose):
    acme, northstar = propose('alice'), propose('carol', {**TICKET, 'assignee':'Service Desk'})
    seen = {u: [r['id'] for r in waiting(login(u))] for u in ('alice','bob','carol','dave')}
    assert seen == {'alice':[acme['id']], 'bob':[], 'carol':[northstar['id']], 'dave':[acme['id']]}


def test_list_order_filter_and_limit(login, propose):
    created = [propose()['id'] for _ in range(3)]
    dave = login('dave')
    assert [r['id'] for r in waiting(dave)] == created
    act(dave, {'id':created[0]})
    assert [r['id'] for r in waiting(dave)] == created[1:]
    assert [r['id'] for r in dave.get('/api/agent/runs').json()] == created[::-1]
    assert dave.get('/api/agent/runs', params={'status':'unknown'}).status_code == 422
    assert len(runs.list_visible_runs(User('dave','acme','lead'), limit=2)) == 2


# --- who can decide

@pytest.mark.parametrize('action', ['approve', 'reject'])
def test_only_a_lead_of_the_tenant_can_decide(login, propose, action):
    run = propose()
    assert {u: act(login(u), run, action).status_code for u in ('alice','bob','carol')} == {'alice':403, 'bob':404, 'carol':404}
    assert state(login('dave'), run) == ('waiting_approval', None) and tickets() == []


@pytest.mark.parametrize('user', [User('erin','acme','support'), User('erin','acme','viewer'), User('erin','northstar','lead')])
def test_approver_rule_does_not_rely_on_run_visibility(user):
    with pytest.raises(ApprovalRefused, match='Only a lead of the same tenant'):
        check_approval(user, {'username':'alice', 'tenant_id':'acme'})


def test_nobody_decides_on_their_own_request(login, propose):
    run = propose()
    with db.connect() as conn: conn.execute("UPDATE users SET role='lead' WHERE username='alice'")
    response = act(login('alice'), run)
    assert (response.status_code, response.json()['detail']) == (403, 'You cannot decide on your own request')
    assert state(login('dave'), run) == ('waiting_approval', None) and tickets() == []


# --- one confirmed ticket

def test_approval_creates_the_ticket_that_was_shown(login, model, propose):
    run = propose()
    result = act(login('dave'), run).json()
    [ticket] = tickets()
    assert {k: ticket[k] for k in TICKET} == TICKET and (ticket['requested_by'], ticket['tenant_id']) == ('alice', 'acme')
    assert (result['status'], result['ticket_id'], result['message']) == ('completed', ticket['id'], f"Ticket {ticket['id']} was created.")
    assert (result['approval']['decision'], result['approval']['decided_by']) == ('approved', 'dave') and result['finished_at']
    assert len(model.requests) == 1


def raises(error):
    def create(*args, **kwargs): raise error
    return create


@pytest.mark.parametrize('broken', [raises(system.TicketError('timeout')), raises(RuntimeError('bug')), lambda *a, **k: None, lambda *a, **k: ' '])
def test_no_ticket_id_is_never_reported_as_done(login, propose, monkeypatch, broken):
    run, dave = propose(), login('dave')
    monkeypatch.setattr(system, 'create_ticket', broken)
    result = act(dave, run).json()
    assert (result['status'], result['reason'], result['ticket_id']) == ('escalated', 'ticket_error', None)
    assert result['message'].startswith('The ticket is not confirmed')
    last = dave.get(f"/api/agent/runs/{run['id']}/audit").json()[-1]
    assert last['event'] == 'ticket_failed' and 'bug' not in str(last)


def test_retry_after_a_lost_answer_finds_the_existing_ticket(login, propose, monkeypatch):
    run, dave = propose(), login('dave')
    def lost(*args, **kwargs):
        REAL_CREATE(*args, **kwargs)
        raise system.TicketError('timeout')
    monkeypatch.setattr(system, 'create_ticket', lost)
    assert act(dave, run).json()['reason'] == 'ticket_error' and len(tickets()) == 1
    monkeypatch.setattr(system, 'create_ticket', REAL_CREATE)
    result = act(dave, run).json()
    [ticket] = tickets()
    assert (result['status'], result['ticket_id']) == ('completed', ticket['id'])


def test_approving_twice_returns_the_same_ticket(login, propose):
    run, dave = propose(), login('dave')
    first, second = act(dave, run), act(dave, run)
    assert (first.status_code, second.status_code) == (200, 200)
    assert first.json()['ticket_id'] == second.json()['ticket_id'] and len(tickets()) == 1


def test_ten_approvals_at_once(login, propose, monkeypatch):
    run, calls, barrier = propose(), [], threading.Barrier(10)
    clients = [login('dave') for _ in range(10)]
    def slow(*args, **kwargs):
        calls.append(1); time.sleep(0.1)
        return REAL_CREATE(*args, **kwargs)
    monkeypatch.setattr(system, 'create_ticket', slow)
    def approve(client):
        barrier.wait()
        return act(client, run).status_code
    with ThreadPoolExecutor(10) as pool: codes = list(pool.map(approve, clients))
    assert len(tickets()) == 1 and len(calls) == 1
    assert 200 in codes and set(codes) <= {200, 409}
    assert state(clients[0], run) == ('completed', None)


# --- controls run again

def test_requester_lost_the_role(login, propose):
    run, dave = propose(), login('dave')
    with db.connect() as conn: conn.execute("UPDATE users SET role='viewer' WHERE username='alice'")
    assert act(dave, run).status_code == 409
    assert state(dave, run) == ('rejected', 'permission_denied') and tickets() == []
    assert dave.get(f"/api/agent/runs/{run['id']}/audit").json()[-1]['event'] == 'request_blocked'


def test_rules_changed_while_waiting(login, propose, monkeypatch):
    run, dave = propose(), login('dave')
    monkeypatch.setitem(ticket_policy._POLICIES, 'acme', ticket_policy.TicketPolicy(('P4',), ('IT Support',)))
    response = act(dave, run)
    assert response.status_code == 409 and 'priority is not allowed (allowed: P4)' in response.json()['detail']
    assert state(dave, run) == ('rejected', 'args_not_allowed') and tickets() == []
    last = dave.get(f"/api/agent/runs/{run['id']}/trace").json()['steps'][-1]
    assert (last['type'], last['name']) == ('guardrail', 'check_ticket_args')


def test_blocked_retry_stays_unconfirmed(login, propose, monkeypatch):
    """The first attempt may have created the ticket, so the run must not claim that none exists."""
    run, dave = propose(), login('dave')
    monkeypatch.setattr(system, 'create_ticket', raises(system.TicketError('timeout')))
    act(dave, run)
    with db.connect() as conn: conn.execute("UPDATE users SET role='viewer' WHERE username='alice'")
    assert act(dave, run).status_code == 409
    assert state(dave, run) == ('escalated', 'ticket_error')


# --- rejection

def test_rejection_is_final(login, propose):
    run, dave = propose(), login('dave')
    result = act(dave, run, 'reject').json()
    assert (result['status'], result['reason'], result['message']) == ('rejected', 'rejected_by_approver', 'No ticket was created. The proposal was rejected.')
    assert result['approval']['decided_by'] == 'dave' and result['finished_at']
    assert act(dave, run).status_code == 409 and act(dave, run, 'reject').status_code == 409
    assert state(dave, run) == ('rejected', 'rejected_by_approver') and tickets() == []


def test_completed_run_cannot_be_rejected(login, propose):
    run, dave = propose(), login('dave')
    act(dave, run)
    assert act(dave, run, 'reject').status_code == 409
    assert state(dave, run) == ('completed', None) and len(tickets()) == 1


@pytest.mark.parametrize('action', ['approve', 'reject'])
def test_other_runs_cannot_be_decided(login, model, action):
    dave = login('dave')
    upload(dave)
    model.script(reply('{"answer":"Three days.","citation_ids":[1]}'))
    question = dave.post('/api/agent/runs', json={'message':'Can I work from home?'}).json()
    model.script(reply('Ticket created!'))
    no_proposal = login('alice').post('/api/agent/runs', json={'message':'Please open a ticket'}).json()
    assert act(dave, question, action).status_code == 403   # their own run
    assert act(dave, no_proposal, action).status_code == 409 and tickets() == []


def test_proposal_from_before_this_version(login):
    old = runs.start_run(User('alice','acme','support'), 'agent', 'v', 1)
    with db.connect() as conn: runs.set_status(conn, old.id, 'waiting_approval', proposal={**TICKET, 'priority':'P1'})
    dave = login('dave')
    assert waiting(dave) == [] and act(dave, {'id':old.id}).status_code == 409 and act(dave, {'id':old.id}, 'reject').status_code == 409
    assert tickets() == []


# --- decision and record belong together

@pytest.mark.parametrize('action, event', [('approve', 'approved'), ('reject', 'rejected')])
def test_failed_audit_write_undoes_the_decision(login, propose, monkeypatch, action, event):
    run, dave, write = propose(), login('dave'), audit.write
    def broken(conn, name, *args, **detail):
        if name == event: raise RuntimeError('audit unavailable')
        write(conn, name, *args, **detail)
    monkeypatch.setattr(audit, 'write', broken)
    with pytest.raises(RuntimeError): act(dave, run, action)
    monkeypatch.setattr(audit, 'write', write)
    assert state(dave, run) == ('waiting_approval', None) and tickets() == []
    assert act(dave, run).json()['status'] == 'completed'


@pytest.mark.parametrize('ticket', [TICKET, {**TICKET, 'priority':'P1'}])
def test_failed_audit_write_stores_no_proposal(login, propose, monkeypatch, ticket):
    def broken(*args, **detail): raise RuntimeError('audit unavailable')
    monkeypatch.setattr(audit, 'write', broken)
    with pytest.raises(RuntimeError): propose(ticket=ticket)
    assert rows('SELECT status, proposal FROM agent_runs') == [{'status':'failed', 'proposal':None}]
    assert rows('SELECT * FROM approvals') == []


# --- trace and restart

def test_trace_continues_with_the_wait_and_the_creation(login, propose):
    run, dave = propose(), login('dave')
    earlier = (datetime.fromisoformat(db.utcnow()) - timedelta(minutes=10)).isoformat()
    with db.connect() as conn: conn.execute('UPDATE approvals SET requested_at=?', (earlier,))
    act(dave, run)
    trace = dave.get(f"/api/agent/runs/{run['id']}/trace").json()
    assert [(s['step'], s['type'], s['name']) for s in trace['steps']][1:] == [(2,'tool','create_ticket'), (3,'approval','approve'), (4,'tool','ticket_system')]
    latency = trace['totals']['latency_ms']
    assert latency['approval'] == pytest.approx(600_000, abs=10_000) and latency['tool'] + latency['model'] < 10_000


@pytest.mark.parametrize('created', [True, False])
def test_stopped_while_the_ticket_was_being_created(login, propose, monkeypatch, created):
    run, dave = propose(), login('dave')
    def stopped(*args, **kwargs):
        if created: REAL_CREATE(*args, **kwargs)
        raise KeyboardInterrupt
    monkeypatch.setattr(system, 'create_ticket', stopped)
    with pytest.raises(KeyboardInterrupt):
        approval.approve(runs.get_visible_run(run['id'], User('dave','acme','lead')), User('dave','acme','lead'))
    assert state(dave, run) == ('running', None) and act(dave, run).status_code == 409
    monkeypatch.setattr(system, 'create_ticket', REAL_CREATE)
    with TestClient(main.app): pass   # runs the startup code again
    assert state(dave, run) == ('escalated', 'ticket_error')
    result = act(dave, run).json()
    [ticket] = tickets()
    assert (result['status'], result['ticket_id']) == ('completed', ticket['id'])
