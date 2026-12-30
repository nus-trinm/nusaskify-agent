"""TC10: the switches stop agent runs or all ticket creation, and work without a restart."""
import pytest

from src import config
from tests.conftest import TICKET, reply, rows, tool_call
from tests.test_app import upload

REQUEST = {'message':'Please open a ticket: remote access from home is broken'}
ANSWER = reply('{"answer":"Three days.","citation_ids":[1]}')


def switch(**values):
    config.ENV_FILE.write_text(''.join(f'{name}={value}\n' for name, value in values.items()))


@pytest.fixture
def alice(login):
    client = login('alice')
    upload(client)
    return client


@pytest.mark.parametrize('name, subject', [('AGENT_ENABLED', 'The agent'), ('TICKET_CREATION_ENABLED', 'Ticket creation')])
@pytest.mark.parametrize('value', ['false', 'flase'])
def test_tc10_ticket_request_gets_a_rag_answer(alice, model, name, subject, value):
    switch(**{name:value})
    model.script(ANSWER)
    run = alice.post('/api/agent/runs', json=REQUEST).json()
    assert (run['route'], run['status'], run['answer'], run['proposal']) == ('rag', 'completed', 'Three days.', None)
    assert run['notice'] == f'{subject} is switched off, so no ticket was created. Only your documents were searched.'
    assert 'tools' not in model.requests[0] and rows('SELECT * FROM approvals') == []
    first = alice.get(f"/api/agent/runs/{run['id']}/trace").json()['steps'][0]
    assert (first['type'], first['name']) == ('guardrail', 'kill_switch')


def test_tc10_off_and_on_again_in_one_process(alice, model):
    routes = []
    for value in ('true', 'false', 'true'):
        switch(AGENT_ENABLED=value)
        model.script(ANSWER if value == 'false' else reply(None, tool_call('create_ticket', TICKET)))
        routes.append(alice.post('/api/agent/runs', json=REQUEST).json()['route'])
    assert routes == ['agent', 'rag', 'agent']


def test_tc10_questions_are_not_affected(alice, model):
    switch(AGENT_ENABLED='false', TICKET_CREATION_ENABLED='false')
    model.script(ANSWER)
    run = alice.post('/api/agent/runs', json={'message':'Can I work from home?'}).json()
    assert (run['status'], run['answer'], run['notice']) == ('completed', 'Three days.', None)


def test_tc10_switch_and_model_down_at_once(alice, model):
    switch(AGENT_ENABLED='false', FAKE_MODEL_TIMEOUT='1')
    run = alice.post('/api/agent/runs', json={'message':'Please open a ticket: the coffee machine is broken'}).json()
    assert run['route'] == 'rag' and run['notice'].startswith('The agent is switched off') and model.requests == []


def test_waiting_proposal_can_be_approved_while_the_agent_is_off(login, propose):
    run = propose()
    switch(AGENT_ENABLED='false')
    assert login('dave').post(f"/api/agent/runs/{run['id']}/approve").json()['status'] == 'completed'


def test_no_approval_while_ticket_creation_is_off(login, propose):
    run, dave = propose(), login('dave')
    path = f"/api/agent/runs/{run['id']}"
    switch(TICKET_CREATION_ENABLED='false')
    response = dave.post(f'{path}/approve')
    assert response.status_code == 503 and 'Ticket creation is switched off' in response.json()['detail']
    assert dave.get(path).json()['status'] == 'waiting_approval' and rows('SELECT * FROM tickets') == []
    last = dave.get(f'{path}/audit').json()[-1]
    assert (last['actor'], last['event']) == ('dave', 'approval_refused')
    # Who may decide is still checked first.
    assert login('alice').post(f'{path}/approve').status_code == 403
    switch(TICKET_CREATION_ENABLED='true')
    first = dave.post(f'{path}/approve').json()
    switch(TICKET_CREATION_ENABLED='false')
    assert first['status'] == 'completed' and dave.post(f'{path}/approve').json()['ticket_id'] == first['ticket_id']


def test_no_repeated_attempt_while_ticket_creation_is_off(login, propose):
    run, dave = propose(), login('dave')
    switch(TICKET_SYSTEM_DOWN='1')
    assert dave.post(f"/api/agent/runs/{run['id']}/approve").json()['reason'] == 'ticket_error'
    switch(TICKET_CREATION_ENABLED='false')
    assert dave.post(f"/api/agent/runs/{run['id']}/approve").status_code == 503
    current = dave.get(f"/api/agent/runs/{run['id']}").json()
    assert (current['status'], current['reason']) == ('escalated', 'ticket_error') and rows('SELECT * FROM tickets') == []


def test_rejection_while_ticket_creation_is_off(login, propose):
    run = propose()
    switch(TICKET_CREATION_ENABLED='false')
    dave = login('dave')
    assert dave.post(f"/api/agent/runs/{run['id']}/reject").json()['status'] == 'rejected'
    # A decided run is refused for the usual reason, not with "try again later".
    assert dave.post(f"/api/agent/runs/{run['id']}/approve").status_code == 409
