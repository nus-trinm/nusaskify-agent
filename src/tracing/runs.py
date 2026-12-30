"""Runs and their trace steps.

Runs and steps hold IDs, counts and fixed phrases only. Never pass message text,
prompts, model replies, search queries or document text to this module. The one
exception is the proposed ticket, which an approver has to read.
"""
import json
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from src import config, db
from src.tracing import cost

LATENCY_TYPES = ('retrieval', 'model', 'tool', 'approval')

_active_run = ContextVar('active_run', default=None)


@dataclass
class ActiveRun:
    id: str
    steps: int = 0


@dataclass
class Step:
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_estimated: bool = False
    chunk_ids: list[int] = field(default_factory=list)
    error: str | None = None
    summary: str = ''


def start_run(user, route, prompt_version, message_length) -> ActiveRun:
    run = ActiveRun(str(uuid.uuid4()))
    with db.connect() as conn:
        conn.execute('''INSERT INTO agent_runs(id,username,tenant_id,route,status,model,prompt_version,message_length,created_at)
                        VALUES(?,?,?,?,'running',?,?,?,?)''',
                     (run.id, user.username, user.tenant_id, route, config.LLM_MODEL, prompt_version, message_length, db.utcnow()))
    return run


@contextmanager
def activate(run):
    """Record every step inside this block under the given run."""
    token = _active_run.set(run)
    try:
        yield run
    finally:
        _active_run.reset(token)


def resume_run(run_id) -> ActiveRun:
    """Continue the trace of an earlier run, also after a restart."""
    with db.connect() as conn:
        return ActiveRun(run_id, conn.execute('SELECT coalesce(max(step),0) FROM trace_steps WHERE run_id=?', (run_id,)).fetchone()[0])


def set_status(conn, run_id, status, reason=None, proposal=None, source_chunk_ids=None):
    """Change the status in the caller's transaction. A saved proposal and its sources are kept."""
    finished_at = None if status == 'waiting_approval' else db.utcnow()
    conn.execute('''UPDATE agent_runs SET status=?, reason=?, finished_at=?, proposal=coalesce(?,proposal),
                    source_chunk_ids=coalesce(?,source_chunk_ids) WHERE id=?''',
                 (status, reason, finished_at, json.dumps(proposal) if proposal else None,
                  None if source_chunk_ids is None else json.dumps(list(source_chunk_ids)), run_id))


def finish_run(run_id, status, reason=None, source_chunk_ids=()):
    with db.connect() as conn:
        set_status(conn, run_id, status, reason, source_chunk_ids=source_chunk_ids)


def mark_interrupted():
    """Close runs that a stopped server left open. Assumes a single server process."""
    with db.connect() as conn:
        conn.execute("UPDATE agent_runs SET status='failed', reason='interrupted', finished_at=? WHERE status='running'", (db.utcnow(),))


@contextmanager
def step(type, name):
    """Time a block and save it as a step, also when it fails. Does nothing without an active run."""
    run, record, started = _active_run.get(), Step(), time.perf_counter()
    try:
        yield record
    except Exception as exc:
        record.error = record.error or _error_code(exc)
        raise
    finally:
        if run:
            _save(run, type, name, (time.perf_counter() - started) * 1000, record)


def record(type, name, summary, error=None, latency_ms=0.0):
    """Save a step that is not a timed block, such as a guardrail decision or the wait for an approver."""
    run = _active_run.get()
    if run:
        _save(run, type, name, latency_ms, Step(summary=summary, error=error))


def _error_code(exc):
    """Describe an exception without its message, which can repeat the prompt."""
    if getattr(exc, 'code', None):
        return exc.code
    status = getattr(exc, 'status_code', None)
    return f'{type(exc).__name__} {status}' if status else type(exc).__name__


def _save(run, type, name, latency_ms, step):
    run.steps += 1
    price = cost.model_cost(step.input_tokens, step.output_tokens) if step.input_tokens is not None else None
    with db.connect() as conn:
        conn.execute('''INSERT INTO trace_steps(run_id,step,type,name,latency_ms,input_tokens,output_tokens,
                        tokens_estimated,cost,chunk_ids,error,summary) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
                     (run.id, run.steps, type, name, round(latency_ms, 1), step.input_tokens, step.output_tokens,
                      step.tokens_estimated, price, json.dumps(step.chunk_ids), step.error, step.summary))


def get_visible_run(run_id, user):
    """Return a run its requester or a lead of the same tenant may see, otherwise None."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM agent_runs WHERE id=? AND tenant_id=? AND (username=? OR ?='lead')",
                           (run_id, user.tenant_id, user.username, user.role)).fetchone()
    return _load(row) if row else None


def list_visible_runs(user, status=None, limit=50):
    """Return the runs a user may see. Waiting runs come oldest first, others newest first."""
    waiting = status == 'waiting_approval'
    with db.connect() as conn:
        rows = conn.execute(f'''SELECT * FROM agent_runs WHERE tenant_id=? AND (username=? OR ?='lead') AND (? IS NULL OR status=?)
                                {'AND id IN (SELECT run_id FROM approvals)' if waiting else ''}
                                ORDER BY created_at {'ASC' if waiting else 'DESC'} LIMIT ?''',
                            (user.tenant_id, user.username, user.role, status, status, limit)).fetchall()
    return [_load(row) for row in rows]


def _load(row):
    run = dict(row)
    run['proposal'] = json.loads(run['proposal']) if run['proposal'] else None
    run['source_chunk_ids'] = json.loads(run['source_chunk_ids'])
    return run


def get_steps(run_id):
    with db.connect() as conn:
        rows = conn.execute('SELECT * FROM trace_steps WHERE run_id=? ORDER BY step', (run_id,)).fetchall()
    steps = []
    for row in rows:
        item = dict(row)
        item.pop('run_id')
        item['tokens_estimated'] = bool(item['tokens_estimated'])
        item['chunk_ids'] = json.loads(item['chunk_ids'])
        steps.append(item)
    return steps


# The provider may charge for these calls although no token count came back.
_MAYBE_CHARGED = ('timeout', 'invalid_response')


def totals(steps):
    """Sum a trace. The cost is unknown (None) if any model call has an unknown cost."""
    calls = [s for s in steps if s['input_tokens'] is not None]
    costs = [s['cost'] for s in calls] + [None for s in steps if s['type'] == 'model' and s['error'] in _MAYBE_CHARGED]
    return {'input_tokens': sum(s['input_tokens'] for s in calls),
            'output_tokens': sum(s['output_tokens'] for s in calls),
            'tokens_estimated': any(s['tokens_estimated'] for s in calls),
            'cost_usd': None if None in costs else sum(costs),
            'latency_ms': {t: round(sum(s['latency_ms'] for s in steps if s['type'] == t), 1) for t in LATENCY_TYPES}}
