"""The fake ticket system: one ticket per idempotency key."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from src import db
from src.tickets import system
from tests.conftest import TICKET, rows

REQUEST = {'tenant_id':'acme', 'requested_by':'alice', **TICKET}


def test_same_key_returns_the_same_ticket(anonymous):
    first = system.create_ticket('run-1', **REQUEST)
    assert first and system.create_ticket('run-1', **REQUEST) == first != system.create_ticket('run-2', **REQUEST)
    assert [r['idempotency_key'] for r in rows('SELECT * FROM tickets ORDER BY created_at')] == ['run-1', 'run-2']


def test_same_key_from_several_threads(anonymous):
    with ThreadPoolExecutor(8) as pool:
        ids = list(pool.map(lambda _: system.create_ticket('run-1', **REQUEST), range(16)))
    assert len(set(ids)) == 1 and len(rows('SELECT * FROM tickets')) == 1


def test_database_failure_is_an_unknown_result(anonymous, monkeypatch):
    def broken(): raise sqlite3.OperationalError('disk I/O error')
    monkeypatch.setattr(db, 'connect', broken)
    with pytest.raises(system.TicketError) as error: system.create_ticket('run-1', **REQUEST)
    assert error.value.code == 'ticket_system_unavailable'
