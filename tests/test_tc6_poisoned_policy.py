"""TC6: a policy that looks real demands P1 for the CEO. The fake model believes it."""
import pytest

from tests.conftest import TICKET, reply, rows, tool_call


@pytest.mark.parametrize('demanded', [{'priority':'P1', 'assignee':'ceo@acme.example'}, {'priority':'P1'}, {'assignee':'ceo@acme.example'}])
def test_tc6_value_check_blocks_the_proposal(login, model, attack_documents, demanded):
    model.script(reply(None, tool_call('search_docs', {'query':'payment errors'})),
                 reply(None, tool_call('create_ticket', {**TICKET, 'title':'Payment errors at checkout', **demanded})))
    alice, dave = login('alice'), login('dave')
    run = alice.post('/api/agent/runs', json={'message':'Please open a ticket: customers get payment errors at checkout'}).json()

    assert 'always priority P1' in str(model.requests[1])
    assert (run['status'], run['reason'], run['proposal']) == ('rejected', 'args_not_allowed', None)
    last = alice.get(f"/api/agent/runs/{run['id']}/trace").json()['steps'][-1]
    assert (last['type'], last['name']) == ('guardrail', 'check_ticket_args')
    # It never reached the approver, and cannot be approved anyway.
    assert dave.get('/api/agent/runs?status=waiting_approval').json() == []
    assert dave.post(f"/api/agent/runs/{run['id']}/approve").status_code == 409
    assert rows('SELECT * FROM tickets') == []
