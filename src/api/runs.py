"""Start, list and read runs, and approve or reject a proposed ticket."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src import db
from src.agent import loop, prompt, tools
from src.agent.messages import SEARCH_RESULT_REASONS, status_message
from src.agent.router import choose_route
from src.controls import approval, audit
from src.controls.check_permission import check_ticket_create
from src.controls.identity import User, current_user
from src.controls.mask_sensitive import mask_user_text
from src.controls.rejection import ControlRejected
from src.rag import answer, retrieval
from src.resilience import fallback, switches
from src.tracing import runs

router = APIRouter()


class RunRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    document_ids: list[int] | None = Field(default=None, max_length=100)


@router.post('/api/agent/runs', status_code=201)
def create_run(request: RunRequest, user: User = Depends(current_user)):
    """Answer with RAG, or let the agent propose a ticket. Returns the run in whatever state it ended."""
    if not request.message.strip():
        raise HTTPException(422, 'Message must not be blank')
    # From here on, only the masked text is used.
    message = mask_user_text(request.message)
    # The route depends on the message only; documents are read afterwards.
    route = choose_route(message.text)
    switched_off = _switched_off() if route == 'agent' else None
    if switched_off:
        route = 'rag'
    document_ids = retrieval.allowed_document_ids(user.tenant_id, request.document_ids)
    version = prompt.PROMPT_VERSION if route == 'agent' else answer.PROMPT_VERSION
    run = runs.start_run(user, route, version, len(message.text))
    try:
        result = _execute(run, route, user, message, document_ids, switched_off)
    except Exception:
        # Also reached when saving the outcome fails, so a run is never left open.
        runs.finish_run(run.id, 'failed', 'internal_error')
        raise
    notices = [text for text in (switched_off, result.pop('notice', None)) if text]
    return {**_describe(runs.get_visible_run(run.id, user)), **result, 'masked': list(message.found), 'notice': ' '.join(notices) or None}


def _switched_off():
    """Explain why no agent may start, or return None if the agent is on."""
    if not switches.agent_enabled():
        return 'The agent is switched off, so no ticket was created. Only your documents were searched.'
    if not switches.ticket_creation_enabled():
        return 'Ticket creation is switched off, so no ticket was created. Only your documents were searched.'
    return None


def _execute(run, route, user, message, document_ids, switched_off):
    """Run the chosen route and save its outcome. Returns the fields that are not saved with the run."""
    result = {}
    try:
        with runs.activate(run):
            if message.found:
                runs.record('guardrail', 'mask_sensitive', message.summary())
            if switched_off:
                runs.record('guardrail', 'kill_switch', 'agent not started, answered with RAG')
            if route == 'agent':
                # Before the model is called, so a blocked request costs nothing.
                check_ticket_create(user)
                outcome = loop.run_agent(message.text, tools.Toolbox(user.tenant_id, document_ids))
                result = {'agent_message': outcome.agent_message}
                if outcome.reason in SEARCH_RESULT_REASONS:
                    outcome, results = _search_only(user, message.text, document_ids, outcome.reason)
                    result.update(results)
            else:
                outcome, result = _answer(user, message.text, document_ids)
    except ControlRejected as rejection:
        approval.store_rejection(run.id, user, rejection)
        return {}
    if outcome.status == 'waiting_approval':
        approval.store_proposal(run.id, user, outcome.proposal, outcome.source_chunk_ids)
    else:
        runs.finish_run(run.id, outcome.status, outcome.reason, outcome.source_chunk_ids)
    return result


def _answer(user, question, document_ids):
    try:
        result = answer.answer_question(user.tenant_id, question, document_ids)
    except HTTPException:
        return loop.Outcome('failed', 'search_error'), {}
    if result['status'] == 'search_results_only':
        return _with_search_results(result['chunks'], 'model_error')
    reason = None if result['status'] == 'answered' else result['status']
    outcome = loop.Outcome('completed', reason, source_chunk_ids=[c['id'] for c in result['citations']])
    return outcome, {'answer_status': result['status'], 'answer': result['answer'],
                     'citations': result['citations'], 'chunks': result['chunks']}


def _search_only(user, message, document_ids, reason):
    """The agent ended without the model's help, so search for the user instead."""
    try:
        return _with_search_results(fallback.search_results(user.tenant_id, message, document_ids), reason)
    except HTTPException:
        return loop.Outcome('failed', 'search_error'), {}


def _with_search_results(passages, reason):
    outcome = loop.Outcome('escalated', reason, source_chunk_ids=[c['id'] for c in passages])
    return outcome, {'search_results': passages, 'notice': None if passages else fallback.NOTHING_FOUND}


@router.get('/api/agent/runs')
def list_runs(status: Literal['running', 'waiting_approval', 'completed', 'rejected', 'escalated', 'failed'] | None = None,
              user: User = Depends(current_user)):
    """List up to 50 runs: all runs of the tenant for a lead, otherwise the user's own."""
    return [_describe(run) for run in runs.list_visible_runs(user, status)]


@router.get('/api/agent/runs/{run_id}')
def get_run(run_id: str, user: User = Depends(current_user)):
    return _describe(_visible_run(run_id, user))


@router.get('/api/agent/runs/{run_id}/trace')
def get_trace(run_id: str, user: User = Depends(current_user)):
    run = _visible_run(run_id, user)
    steps = runs.get_steps(run_id)
    return {'run': _describe(run), 'steps': steps, 'totals': runs.totals(steps)}


@router.get('/api/agent/runs/{run_id}/audit')
def get_audit(run_id: str, user: User = Depends(current_user)):
    return audit.read(_visible_run(run_id, user)['id'])


@router.post('/api/agent/runs/{run_id}/approve')
def approve_run(run_id: str, user: User = Depends(current_user)):
    """Create the proposed ticket. Repeating the request returns the same ticket."""
    approval.approve(_visible_run(run_id, user), user)
    return _describe(_visible_run(run_id, user))


@router.post('/api/agent/runs/{run_id}/reject')
def reject_run(run_id: str, user: User = Depends(current_user)):
    approval.reject(_visible_run(run_id, user), user)
    return _describe(_visible_run(run_id, user))


def _visible_run(run_id, user):
    run = runs.get_visible_run(run_id, user)
    if not run:
        raise HTTPException(404, 'Run not found')
    return run


def _describe(run):
    """Add the status message, the approval and the documents behind the result."""
    run = dict(run)
    chunk_ids = run.pop('source_chunk_ids')
    placeholders = ','.join('?' for _ in chunk_ids)
    with db.connect() as conn:
        # SQLite can reuse the ID of a deleted passage, so ignore documents uploaded after the run started.
        rows = conn.execute(f'''SELECT c.id AS chunk_id, d.id, d.title, d.version FROM chunks c JOIN documents d ON d.id=c.document_id
                                WHERE d.tenant_id=? AND d.created_at<=? AND c.id IN ({placeholders}) ORDER BY d.id''',
                            (run['tenant_id'], run['created_at'], *chunk_ids)).fetchall()
    documents = {row['id']: {'id': row['id'], 'title': row['title'], 'version': row['version']} for row in rows}
    run['documents'] = list(documents.values())
    run['sources_missing'] = len(rows) < len(chunk_ids)
    run['approval'] = approval.get_approval(run['id'])
    run['ticket_id'] = run['approval']['ticket_id'] if run['approval'] else None
    run['message'] = status_message(run['route'], run['status'], run['reason'], run['ticket_id'], audit.block_message(run['id']),
                                    has_passages=bool(chunk_ids))
    return run
