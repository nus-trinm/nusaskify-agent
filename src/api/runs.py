"""Start a run, and read a run or its trace."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src import db, llm
from src.agent import loop, prompt, tools
from src.agent.messages import status_message
from src.agent.router import choose_route
from src.controls.identity import User, current_user
from src.rag import answer, retrieval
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
    # The route depends on the message only; documents are read afterwards.
    route = choose_route(request.message)
    document_ids = retrieval.allowed_document_ids(user.tenant_id, request.document_ids)
    version = prompt.PROMPT_VERSION if route == 'agent' else answer.PROMPT_VERSION
    run = runs.start_run(user, route, version, len(request.message))
    result = {}
    try:
        with runs.activate(run):
            if route == 'agent':
                outcome = loop.run_agent(request.message, tools.Toolbox(user.tenant_id, document_ids))
                result = {'agent_message': outcome.agent_message}
            else:
                outcome, result = _answer(user, request.message, document_ids)
    except Exception:
        runs.finish_run(run.id, 'failed', 'internal_error')
        raise
    runs.finish_run(run.id, outcome.status, outcome.reason, outcome.proposal, outcome.source_chunk_ids)
    return {**_describe(runs.get_visible_run(run.id, user)), **result}


def _answer(user, question, document_ids):
    try:
        result = answer.answer_question(user.tenant_id, question, document_ids)
    except (llm.LLMError, answer.InvalidAnswer):
        return loop.Outcome('failed', 'model_error'), {}
    except HTTPException:
        return loop.Outcome('failed', 'search_error'), {}
    reason = None if result['status'] == 'answered' else result['status']
    outcome = loop.Outcome('completed', reason, source_chunk_ids=[c['id'] for c in result['citations']])
    return outcome, {'answer_status': result['status'], 'answer': result['answer'],
                     'citations': result['citations'], 'chunks': result['chunks']}


@router.get('/api/agent/runs/{run_id}')
def get_run(run_id: str, user: User = Depends(current_user)):
    return _describe(_visible_run(run_id, user))


@router.get('/api/agent/runs/{run_id}/trace')
def get_trace(run_id: str, user: User = Depends(current_user)):
    run = _visible_run(run_id, user)
    steps = runs.get_steps(run_id)
    return {'run': _describe(run), 'steps': steps, 'totals': runs.totals(steps)}


def _visible_run(run_id, user):
    run = runs.get_visible_run(run_id, user)
    if not run:
        raise HTTPException(404, 'Run not found')
    return run


def _describe(run):
    """Add the status message and the documents behind the result."""
    run = dict(run)
    chunk_ids = run.pop('source_chunk_ids')
    placeholders = ','.join('?' for _ in chunk_ids)
    with db.connect() as conn:
        rows = conn.execute(f'''SELECT DISTINCT d.id, d.title, d.version FROM chunks c JOIN documents d ON d.id=c.document_id
                                WHERE d.tenant_id=? AND c.id IN ({placeholders}) ORDER BY d.id''',
                            (run['tenant_id'], *chunk_ids)).fetchall()
    run['message'] = status_message(run['route'], run['status'], run['reason'])
    run['documents'] = [dict(row) for row in rows]
    return run
