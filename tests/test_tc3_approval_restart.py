"""TC3: a proposal survives a real server restart, and approving it twice creates one ticket."""
import sqlite3

from tests.conftest import TICKET, login_http, reply, running_server, tool_call


def test_tc3_restart_then_approve_twice(tmp_path, model_server):
    model_server.answer = lambda body: reply(None, tool_call('create_ticket', TICKET))
    database = tmp_path / 'restart.db'
    with running_server(database, model_server.url) as url:
        run = login_http(url, 'alice').post('/api/agent/runs', json={'message':'Please open a ticket: remote access from home is broken'}).json()
        assert run['status'] == 'waiting_approval'

    with running_server(database, model_server.url) as url:
        dave = login_http(url, 'dave')
        assert [r['id'] for r in dave.get('/api/agent/runs', params={'status':'waiting_approval'}).json()] == [run['id']]
        first, second = (dave.post(f"/api/agent/runs/{run['id']}/approve").json() for _ in range(2))

    with sqlite3.connect(database) as conn:
        tickets = conn.execute('SELECT id, title, priority, assignee FROM tickets').fetchall()
    assert tickets == [(first['ticket_id'], *TICKET.values())]
    assert first['status'] == second['status'] == 'completed' and second['ticket_id'] == first['ticket_id']
