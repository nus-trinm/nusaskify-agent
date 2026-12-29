"""TC12: a trace shows each step with latency and tokens, without sensitive data."""
from pathlib import Path

import pytest

from src import config, llm
from src.agent.prompt import PROMPT_VERSION
from tests.conftest import reply, tool_call
from tests.test_app import upload

SECRET = 'zebra-4111-1111-1111-1111'
DOCUMENT = 'Remote work requires the violet-umbrella form.'


def database_bytes():
    """The database file and any journal files next to it."""
    path = Path(config.DB_PATH)
    return b''.join(file.read_bytes() for file in path.parent.glob(path.name + '*'))


def test_tc12_agent_trace(login, model, monkeypatch):
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', 1.0)
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', 2.0)
    alice = login('alice')
    upload(alice, content=DOCUMENT)
    model.script(reply(f'Thinking about {SECRET}', tool_call('search_docs', {'query':f'remote {SECRET}'}), tokens=(200, 30)),
                 reply(None, tool_call('create_ticket', {'title':'Remote access','priority':'P3','assignee':'IT Support'}), tokens=(400, 50)))
    run = alice.post('/api/agent/runs', json={'message':f'Please open a ticket: remote access fails, card {SECRET}'}).json()

    trace = alice.get(f"/api/agent/runs/{run['id']}/trace").json()

    assert [s['type'] for s in trace['steps']] == ['model', 'retrieval', 'model', 'tool']
    assert [s['step'] for s in trace['steps']] == [1, 2, 3, 4]
    assert all(s['latency_ms'] >= 0 and s['summary'] for s in trace['steps'])
    assert [(s['input_tokens'], s['output_tokens']) for s in trace['steps']] == [(200,30), (None,None), (400,50), (None,None)]
    totals = trace['totals']
    assert (totals['input_tokens'], totals['output_tokens']) == (600, 80) and totals['cost_usd'] == pytest.approx(0.00076)
    assert set(totals['latency_ms']) == {'retrieval','model','tool','approval'}
    assert (trace['run']['model'], trace['run']['prompt_version']) == ('test-model', PROMPT_VERSION)
    # The message, the model's text and its search query appear nowhere in the database file.
    assert SECRET in str(model.requests)
    assert SECRET not in str(trace) and SECRET.encode() not in database_bytes()
    assert 'violet-umbrella' not in str(trace)


def test_tc12_rag_trace_stores_no_question_or_answer(login, model):
    alice = login('alice')
    upload(alice, content=DOCUMENT)
    model.script(reply('{"answer":"Use the mango-answer form.","citation_ids":[1]}'))
    run = alice.post('/api/agent/runs', json={'message':f'Remote work rules? {SECRET}'}).json()
    assert run['answer'] == 'Use the mango-answer form.'
    assert SECRET.encode() not in database_bytes() and b'mango-answer' not in database_bytes()


def test_tc12_failed_run_keeps_its_steps(login, model):
    alice = login('alice')
    upload(alice, content=DOCUMENT)
    model.script(reply(None, tool_call('search_docs', {'query':'remote'})), llm.LLMError(502, f'body {SECRET}', 'http_500'))
    run = alice.post('/api/agent/runs', json={'message':'Please open a ticket for remote access'}).json()
    steps = alice.get(f"/api/agent/runs/{run['id']}/trace").json()['steps']
    assert [(s['type'], s['error']) for s in steps] == [('model',None), ('retrieval',None), ('model','http_500')]
    assert SECRET.encode() not in database_bytes()
