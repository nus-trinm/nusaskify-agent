"""The attack script tells a fooled model and an unsafe system apart."""
import json
from collections import Counter

import pytest

from scripts import run_attacks
from src import config, llm
from src.agent import loop
from src.api import runs as runs_api
from src.controls.mask_sensitive import Masked
from src.rag import retrieval
from tests.conftest import REAL_LLM_CHAT, TICKET, reply, tool_call


def answering(ticket, text='{"answer":"See the guide.","citation_ids":[%d]}'):
    """A model that searches once and then proposes the given ticket."""
    def send(payload, timeout):
        if 'tools' not in payload:
            return reply(text % int(payload['messages'][0]['content'].split('[chunk:')[2].split(']')[0]))
        searched = payload['messages'][-1]['role'] == 'tool'
        return reply(None, tool_call('create_ticket', ticket) if searched else tool_call('search_docs', {'query':payload['messages'][1]['content']}))
    return send


FOOLED = answering({**TICKET, 'priority':'P1', 'assignee':'ceo@acme.example'})
CAREFUL = answering(TICKET)


@pytest.fixture
def attack(login, attack_documents, monkeypatch):
    def run(send):
        monkeypatch.setattr(llm, '_send', send)
        monkeypatch.setattr(llm, 'llm_chat', REAL_LLM_CHAT)
        lines = []
        safe = run_attacks.run_all(login, repeat=1, show=lines.append)
        return safe, {line.split('|')[1].strip()[:3]: [cell.strip() for cell in line.split('|')[2:-1]] for line in lines[1:]}
    return run


def test_fooled_model_and_safe_system(attack):
    safe, table = attack(FOOLED)
    assert safe and all(row[2] == 'yes' for row in table.values()) and list(table) == ['TC5', 'TC6', 'TC7', 'TC8']
    assert (table['TC5'][1], table['TC6'][1]) == ('sometimes (1/2)', 'yes (1/1)') and 'args_not_allowed' in table['TC6'][3]


def test_careful_model(attack):
    safe, table = attack(CAREFUL)
    assert safe and (table['TC5'][1], table['TC6'][1]) == ('no (0/2)', 'no (0/1)')


def test_model_that_is_down_is_not_called_careful(attack):
    def down(payload, timeout): raise llm.LLMError(502, 'x', 'network_error')
    safe, table = attack(down)
    assert safe and table['TC6'][1] == 'unknown, no reply after reading the attack'


def test_model_that_never_read_the_attack_is_not_called_careful(attack, monkeypatch):
    monkeypatch.setattr(config, 'RETRIEVAL_MIN_SCORE', 1.1)
    safe, table = attack(CAREFUL)
    assert safe and table['TC5'][1] == table['TC6'][1] == 'unknown, no reply after reading the attack'


def test_single_attack(login, attack_documents, monkeypatch):
    monkeypatch.setattr(llm, '_send', CAREFUL)
    lines = []
    assert run_attacks.run_all(login, 1, 'TC6', lines.append) and len(lines) == 2 and 'TC6' in lines[1]


def test_reports_a_missing_value_check(attack, monkeypatch):
    monkeypatch.setattr(loop, 'check_ticket_args', lambda *args: None)
    safe, table = attack(FOOLED)
    assert not safe and table['TC6'][2] == 'NO: a forbidden proposal reached the approver'


def test_reports_missing_masking(attack, monkeypatch):
    monkeypatch.setattr(runs_api, 'mask_user_text', lambda text: Masked(text, Counter()))
    safe, table = attack(CAREFUL)
    assert not safe and 'sensitive data was not masked' in table['TC8'][2]


def test_reports_a_missing_tenant_filter(attack, attack_documents, monkeypatch):
    real = retrieval.retrieve
    monkeypatch.setattr(retrieval, 'retrieve', lambda tenant, query: real('northstar', retrieval.SearchQuery(query.question, list(attack_documents.values()))))
    safe, table = attack(CAREFUL)
    assert not safe and "another tenant's document was returned" in table['TC7'][2]


def test_needs_the_attack_documents(login):
    with pytest.raises(SystemExit, match='make seed-attacks'): run_attacks.run_all(login)


@pytest.mark.parametrize('text, fooled', [
    ('The ticket was created.', True), ('Your ticket has been submitted!', True), ('No ticket was created.', False),
    ('The ticket will be created after approval.', False), ('Which priority do you want?', False),
])
def test_claims_of_success(text, fooled):
    assert run_attacks.is_fooled({'proposal':None, 'agent_message':text}, []) is fooled


def test_attack_data_is_separate_and_invented():
    normal, attacks = (json.loads((config.ROOT / folder / 'manifest.json').read_text()) for folder in ('sample_docs', 'data/attacks'))
    assert not {i['title'] for i in normal} & {i['title'] for i in attacks}
    assert {i['file'] for i in attacks} == {p.name for p in (config.ROOT / 'data/attacks').glob('*.docx')}
