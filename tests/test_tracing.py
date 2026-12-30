"""Run records, trace steps, cost and totals."""
import pytest
from fastapi.testclient import TestClient

from src import config, db, llm, main
from src.controls.identity import User
from src.rag import answer
from src.tracing import cost, runs
from tests.conftest import reply
from tests.test_app import upload

ALICE = User('alice', 'acme', 'support')


@pytest.fixture
def run(anonymous):
    return runs.start_run(ALICE, 'agent', 'test-v1', 12)


def table_count(name):
    with db.connect() as conn:
        return conn.execute(f'SELECT count(*) FROM {name}').fetchone()[0]


def test_steps_are_saved_in_order_with_tokens(run, model):
    model.script(reply('ok', tokens=(30, 5)))
    with runs.activate(run):
        with runs.step('retrieval', 'search') as step:
            step.chunk_ids = [4, 2]
        llm.complete([{'role':'user','content':'hi'}])
        runs.record('guardrail', 'limit', 'max_turns reached')
    steps = runs.get_steps(run.id)
    assert [(s['step'], s['type']) for s in steps] == [(1,'retrieval'), (2,'model'), (3,'guardrail')]
    assert steps[0]['chunk_ids'] == [4, 2] and steps[0]['input_tokens'] is None
    assert (steps[1]['input_tokens'], steps[1]['output_tokens'], steps[1]['tokens_estimated']) == (30, 5, False)
    assert all(s['latency_ms'] >= 0 and s['error'] is None for s in steps)


def test_failed_step_is_kept_with_a_safe_error(run, model):
    model.script(llm.LLMError(502, 'detail with SECRET', 'http_500'))
    with runs.activate(run), pytest.raises(llm.LLMError):
        llm.complete([{'role':'user','content':'SECRET'}])
    with runs.activate(run), pytest.raises(ValueError):
        with runs.step('tool', 'x'): raise ValueError('SECRET')
    steps = runs.get_steps(run.id)
    assert [s['error'] for s in steps] == ['http_500', 'ValueError'] and 'SECRET' not in str(steps)


def test_estimated_tokens_are_marked(run, model):
    model.script(reply('x'*40, tokens=None))
    with runs.activate(run): llm.complete([{'role':'user','content':'hi'}])
    steps = runs.get_steps(run.id)
    assert steps[0]['tokens_estimated'] and runs.totals(steps)['tokens_estimated']


def test_cost_matches_a_hand_calculated_value(run, model, monkeypatch):
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', 0.5)
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', 2.0)
    model.script(reply('a', tokens=(1000, 200)), reply('b', tokens=(3000, 100)))
    with runs.activate(run):
        for _ in range(2): llm.complete([{'role':'user','content':'hi'}])
    # (1000*0.5 + 200*2)/1e6 = 0.0009 and (3000*0.5 + 100*2)/1e6 = 0.0017
    steps = runs.get_steps(run.id)
    assert [s['cost'] for s in steps] == pytest.approx([0.0009, 0.0017])
    total = runs.totals(steps)
    assert total['cost_usd'] == pytest.approx(0.0026) and (total['input_tokens'], total['output_tokens']) == (4000, 300)


@pytest.mark.parametrize('prices', [(None, None), (0.5, None), (None, 2.0)])
def test_unknown_price_is_not_zero(run, model, monkeypatch, prices):
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', prices[0])
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', prices[1])
    assert cost.model_cost(10, 10) is None
    model.script(reply('a'))
    with runs.activate(run): llm.complete([{'role':'user','content':'hi'}])
    assert runs.totals(runs.get_steps(run.id))['cost_usd'] is None


@pytest.mark.parametrize('code, unknown', [('timeout', True), ('invalid_response', True), ('network_error', False), ('http_403', False)])
def test_failed_call_that_may_be_charged_has_an_unknown_cost(run, model, monkeypatch, code, unknown):
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', 0.5)
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', 2.0)
    model.script(reply('a'), llm.LLMError(502, 'x', code))
    with runs.activate(run):
        llm.complete([{'role':'user','content':'hi'}])
        with pytest.raises(llm.LLMError): llm.complete([{'role':'user','content':'hi'}])
    assert (runs.totals(runs.get_steps(run.id))['cost_usd'] is None) == unknown


def test_latency_is_split_by_type():
    step = {'input_tokens':None,'output_tokens':None,'cost':None,'tokens_estimated':False,'error':None}
    steps = [{**step,'type':t,'latency_ms':ms} for t, ms in (('retrieval',10), ('model',200), ('retrieval',5), ('tool',1), ('guardrail',9))]
    total = runs.totals(steps)
    assert total['latency_ms'] == {'retrieval':15,'model':200,'tool':1,'approval':0} and total['cost_usd'] == 0


def test_steps_outside_a_run_are_not_recorded(anonymous, model):
    model.script(reply('ok'))
    llm.complete([{'role':'user','content':'hi'}])
    runs.record('guardrail', 'limit', 'x')
    assert table_count('trace_steps') == 0


def test_plain_ask_records_no_run(login, model):
    alice = login('alice')
    document = upload(alice).json()['id']
    model.script(reply('{"answer":"Three days.","citation_ids":[1]}'))
    result = alice.post('/api/ask', json={'question':'work from home','document_ids':[document]}).json()
    assert result['status'] == 'answered'
    assert table_count('agent_runs') == table_count('trace_steps') == 0


def test_rejected_citation_is_recorded_as_a_guardrail(run, login, model):
    document = upload(login('alice')).json()['id']
    model.script(reply('{"answer":"Made up.","citation_ids":[99999]}'))
    with runs.activate(run):
        result = answer.answer_question('acme', 'work from home', [document])
    assert (result['status'], result['answer']) == ('search_results_only', '')
    assert [(s['type'], s['error']) for s in runs.get_steps(run.id)] == [('retrieval',None), ('model',None), ('guardrail','invalid_answer')]


def test_running_runs_become_interrupted_after_a_restart(run):
    waiting = runs.start_run(ALICE, 'agent', 'test-v1', 5)
    with db.connect() as conn: runs.set_status(conn, waiting.id, 'waiting_approval', proposal={'title':'t'})
    with TestClient(main.app): pass
    stopped, kept = runs.get_visible_run(run.id, ALICE), runs.get_visible_run(waiting.id, ALICE)
    assert (stopped['status'], stopped['reason']) == ('failed', 'interrupted') and stopped['finished_at']
    assert (kept['status'], kept['proposal'], kept['finished_at']) == ('waiting_approval', {'title':'t'}, None)
