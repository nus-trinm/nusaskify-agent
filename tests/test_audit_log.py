"""The audit log records every ticket decision and cannot be changed."""
import sqlite3

import pytest

from src import db
from src.controls import audit
from tests.conftest import TICKET, rows


def events(client, run):
    return [(r['actor'], r['event']) for r in client.get(f"/api/agent/runs/{run['id']}/audit").json()]


def test_approved_ticket_is_fully_recorded(login, propose):
    run, dave = propose(), login('dave')
    ticket_id = dave.post(f"/api/agent/runs/{run['id']}/approve").json()['ticket_id']
    records = dave.get(f"/api/agent/runs/{run['id']}/audit").json()
    assert [(r['actor'], r['event']) for r in records] == [('alice','proposal_created'), ('dave','approved'), ('dave','ticket_created')]
    assert records[0]['detail'] == {'proposal':TICKET} and records[2]['detail'] == {'ticket_id':ticket_id, **TICKET}
    times = [r['at'] for r in records]
    assert times == sorted(times) and all(times)


def test_rejection_and_refused_attempts_are_recorded(login, propose):
    run = propose()
    assert login('alice').post(f"/api/agent/runs/{run['id']}/approve").status_code == 403
    login('dave').post(f"/api/agent/runs/{run['id']}/reject")
    assert events(login('alice'), run) == [('alice','proposal_created'), ('alice','approval_refused'), ('dave','rejected')]


def test_blocked_proposal_keeps_the_blocked_values(login, propose):
    blocked = {**TICKET, 'priority':'P1'}
    run = propose(ticket=blocked)
    [record] = login('alice').get(f"/api/agent/runs/{run['id']}/audit").json()
    assert (record['actor'], record['event']) == ('alice', 'proposal_blocked')
    assert (record['detail']['control'], record['detail']['reason']) == ('check_ticket_args', 'args_not_allowed')
    assert record['detail']['proposal'] == blocked


def test_repeated_approval_adds_no_second_creation(login, propose):
    run, dave = propose(), login('dave')
    for _ in range(3): dave.post(f"/api/agent/runs/{run['id']}/approve")
    assert [e for _, e in events(dave, run)].count('ticket_created') == 1


@pytest.mark.parametrize('statement', [
    "UPDATE audit_log SET actor='mallory'",
    'DELETE FROM audit_log',
    "INSERT OR REPLACE INTO audit_log(id,at,actor,tenant_id,run_id,event,detail) VALUES(1,'x','mallory','acme','r','approved','{}')",
])
def test_records_cannot_be_changed(anonymous, statement):
    with db.connect() as conn: audit.write(conn, 'approved', 'dave', 'acme', 'r')
    before = rows('SELECT * FROM audit_log')
    with pytest.raises(sqlite3.IntegrityError, match='append-only'):
        with db.connect() as conn: conn.execute(statement)
    assert rows('SELECT * FROM audit_log') == before and before[0]['id'] == 1


def test_only_users_who_see_the_run_see_its_records(login, propose):
    run = propose()
    path = f"/api/agent/runs/{run['id']}/audit"
    assert {u: login(u).get(path).status_code for u in ('alice','dave','bob','carol')} == {'alice':200, 'dave':200, 'bob':404, 'carol':404}
