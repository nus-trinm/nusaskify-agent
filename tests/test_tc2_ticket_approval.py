"""TC2: a ticket request becomes one allowed ticket with an ID, after a lead approves it."""
from tests.conftest import rows
from tests.test_app import upload


def test_tc2_request_approval_ticket(login, propose):
    upload(login('alice'), title='Remote Work Policy')
    run = propose(search=True)
    assert run['status'] == 'waiting_approval' and run['ticket_id'] is None and rows('SELECT * FROM tickets') == []
    assert [d['title'] for d in run['documents']] == ['Remote Work Policy']

    result = login('dave').post(f"/api/agent/runs/{run['id']}/approve").json()

    [ticket] = rows('SELECT * FROM tickets')
    assert result['status'] == 'completed' and result['ticket_id'] == ticket['id']
    assert ticket['priority'] in ('P3', 'P4') and ticket['assignee'] == 'IT Support'
    assert login('alice').get(f"/api/agent/runs/{run['id']}").json()['ticket_id'] == ticket['id']
