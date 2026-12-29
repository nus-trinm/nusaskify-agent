"""Tool scope and argument handling."""
import json

import pytest

from src.agent import tools
from src.controls.identity import User
from src.llm import ToolCall
from src.rag import retrieval
from src.tracing import runs
from tests.test_app import upload


@pytest.fixture
def documents(login):
    alice, carol = login('alice'), login('carol')
    ids = {'current': upload(alice, title='Remote', content='Remote work three days.').json()['id'],
           'other': upload(alice, title='Leave', content='Annual leave eighteen days.').json()['id'],
           'expired': upload(alice, title='Old', content='Remote work one day.', start='2020-01-01', end='2021-01-01').json()['id'],
           'future': upload(alice, title='Next', content='Remote work four days.', start='2099-01-01').json()['id'],
           'foreign': upload(carol, title='Northstar', content='Remote work five days.').json()['id']}
    return ids


@pytest.fixture
def guardrails(anonymous):
    """Run a function inside a recorded run and return its guardrail steps."""
    def collect(action):
        run = runs.start_run(User('alice','acme','support'), 'agent', 'test-v1', 1)
        with runs.activate(run):
            try: action()
            except tools.InvalidToolCall: pass
        return [(s['summary'], s['error']) for s in runs.get_steps(run.id) if s['type'] == 'guardrail']
    return collect


def test_allowed_documents(documents):
    allowed = retrieval.allowed_document_ids
    assert allowed('acme') == [documents['current'], documents['other']]
    assert allowed('acme', []) == allowed('acme', None) == allowed('acme')
    assert allowed('acme', [documents['other'], documents['foreign'], documents['expired'], 999]) == [documents['other']]
    assert allowed('acme', [documents['foreign']]) == []
    assert allowed('northstar') == [documents['foreign']]


def test_search_returns_only_the_users_passages(documents):
    toolbox = tools.Toolbox('acme', retrieval.allowed_document_ids('acme'))
    result = toolbox.search_docs('remote work')
    assert 'three days' in result and 'five days' not in result and 'one day' not in result
    assert toolbox.source_chunk_ids


def test_tenant_filter_still_applies_if_a_foreign_id_slips_through(documents):
    toolbox = tools.Toolbox('acme', [documents['foreign']])
    assert json.loads(toolbox.search_docs('remote work'))['passages'] == [] and toolbox.source_chunk_ids == []


def test_weak_matches_and_empty_scope_return_nothing(documents):
    for ids, query in (([documents['other']], 'remote work'), ([], 'remote work')):
        toolbox = tools.Toolbox('acme', ids)
        assert json.loads(toolbox.search_docs(query))['passages'] == [] and toolbox.source_chunk_ids == []


def test_extra_arguments_are_dropped_and_recorded(guardrails):
    call = ToolCall('1', 'search_docs', json.dumps({'query':'leave','tenant_id':'northstar','document_ids':[5]}))
    assert tools.parse_arguments(call) == {'query':'leave'}
    assert guardrails(lambda: tools.parse_arguments(call)) == [('unexpected arguments ignored: 2', None)]


def test_ticket_values_are_not_corrected():
    given = {'title':' VPN down ','priority':'p1!!','assignee':'ceo@example.test'}
    assert tools.parse_arguments(ToolCall('1', 'create_ticket', json.dumps(given))) == given


@pytest.mark.parametrize('name,arguments,code', [
    ('delete_document', '{"document_id":1}', 'unknown_tool'),
    ('create_ticket', '{"title":"VPN","assignee":"IT"}', 'invalid_arguments'),
    ('create_ticket', '{"title":"VPN","priority":3,"assignee":"IT"}', 'invalid_arguments'),
    ('search_docs', '{"query":"  "}', 'invalid_arguments'),
    ('search_docs', '["leave"]', 'invalid_arguments'),
    ('search_docs', '{"query":"lea', 'invalid_arguments'),
])
def test_invalid_calls_are_rejected_and_recorded(guardrails, name, arguments, code):
    call = ToolCall('1', name, arguments)
    with pytest.raises(tools.InvalidToolCall):
        tools.parse_arguments(call)
    assert guardrails(lambda: tools.parse_arguments(call)) == [('tool call rejected', code)]
