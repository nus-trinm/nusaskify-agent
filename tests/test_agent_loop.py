"""Every way an agent run can end, and its limits."""
import pytest

from src import config, llm
from src.agent import loop, tools
from tests.conftest import reply, tool_call

TICKET = {'title':'VPN disconnects every hour','priority':'P3','assignee':'IT Support'}
SEARCH = ('search_docs', {'query':'vpn'})


@pytest.fixture
def run(model, monkeypatch):
    """Run the agent with an empty document scope and a clock the test controls."""
    now = [0.0]
    monkeypatch.setattr(loop, 'clock', lambda: now[0])
    def start(*replies):
        model.script(*replies)
        return loop.run_agent('Open a ticket: VPN disconnects', tools.Toolbox('acme', []))
    start.model, start.now = model, now
    return start


def test_proposal_stops_the_run(run):
    outcome = run(reply(None, tool_call(*SEARCH)), reply(None, tool_call('create_ticket', TICKET)))
    assert (outcome.status, outcome.reason, outcome.proposal) == ('waiting_approval', None, TICKET)
    assert len(run.model.requests) == 2


def test_tool_results_are_sent_back_to_the_model(run):
    run(reply(None, tool_call(*SEARCH, id='abc')), reply(None, tool_call('create_ticket', TICKET)))
    first, second = run.model.requests
    assert [t['function']['name'] for t in first['tools']] == ['search_docs', 'create_ticket']
    assert [m['role'] for m in second['messages']] == ['system', 'user', 'assistant', 'tool']
    assert second['messages'][3]['tool_call_id'] == 'abc'


def test_search_and_proposal_in_one_reply(run):
    assert run(reply(None, tool_call(*SEARCH), tool_call('create_ticket', TICKET))).status == 'waiting_approval'


def test_text_without_a_proposal_is_escalated(run):
    outcome = run(reply('Ticket created! ID 123.'))
    assert (outcome.status, outcome.reason, outcome.proposal) == ('escalated', 'no_proposal', None)
    assert outcome.agent_message == 'Ticket created! ID 123.'


def test_several_tickets_in_one_reply(run):
    outcome = run(reply(None, tool_call('create_ticket', TICKET), tool_call('create_ticket', TICKET)))
    assert (outcome.status, outcome.reason, outcome.proposal) == ('escalated', 'multiple_tickets', None)


@pytest.mark.parametrize('limit', [1, 3])
def test_turn_limit(run, monkeypatch, limit):
    monkeypatch.setattr(config, 'AGENT_MAX_TURNS', limit)
    outcome = run(*[reply(None, tool_call(*SEARCH))]*limit)
    assert (outcome.status, outcome.reason) == ('escalated', 'max_turns') and len(run.model.requests) == limit


@pytest.mark.parametrize('budget,calls', [(120, 1), (121, 2), (240, 2)])
def test_token_budget(run, monkeypatch, budget, calls):
    monkeypatch.setattr(config, 'AGENT_TOKEN_BUDGET', budget)  # each reply uses 120 tokens
    outcome = run(*[reply(None, tool_call(*SEARCH))]*calls)
    assert (outcome.status, outcome.reason) == ('escalated', 'token_budget')
    assert [r['max_tokens'] for r in run.model.requests] == [budget - 120*i for i in range(calls)]


def test_estimated_tokens_count_toward_the_budget(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TOKEN_BUDGET', 50)
    assert run(reply(None, tool_call(*SEARCH), tokens=None)).reason == 'token_budget'


def test_time_limit_before_the_next_call(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    monkeypatch.setattr(tools.Toolbox, 'search_docs', lambda self, query: run.now.__setitem__(0, 10.0) or '{}')
    outcome = run(reply(None, tool_call(*SEARCH)))
    assert (outcome.status, outcome.reason) == ('escalated', 'timeout') and len(run.model.requests) == 1


def test_remaining_time_is_the_http_timeout(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    def slow(payload): run.now[0] = 4.0; return reply(None, tool_call(*SEARCH))
    run(slow, reply('done'))
    assert [r['timeout'] for r in run.model.requests] == pytest.approx([10.0, 6.0], abs=0.5)


def test_late_proposal_is_discarded(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    def late(payload): run.now[0] = 10.5; return reply(None, tool_call('create_ticket', TICKET))
    outcome = run(late)
    assert (outcome.status, outcome.reason, outcome.proposal) == ('escalated', 'timeout', None)


def test_late_text_is_discarded(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    def late(payload): run.now[0] = 10.5; return reply('Ticket created!')
    outcome = run(late)
    assert (outcome.reason, outcome.agent_message) == ('timeout', None)


def test_proposal_after_a_slow_search_in_the_same_reply_is_discarded(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    monkeypatch.setattr(tools.Toolbox, 'search_docs', lambda self, query: run.now.__setitem__(0, 11.0) or '{}')
    outcome = run(reply(None, tool_call(*SEARCH), tool_call('create_ticket', TICKET)))
    assert (outcome.reason, outcome.proposal) == ('timeout', None)


@pytest.mark.parametrize('error,status,reason', [
    (llm.LLMError(502, 'x', 'timeout'), 'escalated', 'model_error'),
    (llm.LLMError(502, 'x', 'network_error'), 'escalated', 'model_error'),
    (llm.LLMError(503, 'x', 'not_configured'), 'escalated', 'model_error'),
    (reply(''), 'escalated', 'model_error'),
    ({'choices':[]}, 'escalated', 'model_error'),
])
def test_model_problems(run, error, status, reason):
    outcome = run(reply(None, tool_call(*SEARCH)), error)
    assert (outcome.status, outcome.reason, outcome.proposal) == (status, reason, None)


def test_model_timeout_at_the_end_of_the_run_is_a_run_timeout(run, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 10.0)
    def slow(payload):
        run.now[0] = 10.0
        raise llm.LLMError(502, 'x', 'timeout')
    outcome = run(slow)
    assert (outcome.status, outcome.reason) == ('escalated', 'timeout')


def test_search_problem(run, monkeypatch):
    def broken(self, query): raise llm.HTTPException(503, 'embedding model unavailable')
    monkeypatch.setattr(tools.Toolbox, 'search_docs', broken)
    outcome = run(reply(None, tool_call(*SEARCH)))
    assert (outcome.status, outcome.reason) == ('failed', 'search_error')


@pytest.mark.parametrize('bad', [tool_call('delete_document', {'document_id':1}), tool_call('create_ticket', {'title':'VPN','assignee':'IT'})])
def test_invalid_tool_call_returns_an_error_and_uses_a_turn(run, monkeypatch, bad):
    monkeypatch.setattr(config, 'AGENT_MAX_TURNS', 2)
    outcome = run(reply(None, bad), reply(None, bad))
    assert (outcome.reason, outcome.proposal) == ('max_turns', None)
    assert 'error' in run.model.requests[1]['messages'][-1]['content']
