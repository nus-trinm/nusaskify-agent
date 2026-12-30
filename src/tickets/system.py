"""Fake ticket system. The app treats it as external: it can fail, and only its ID proves a ticket.

It has its own table and connection, and nothing else in the app reads that table.
"""
import sqlite3
import uuid

from src import db
from src.resilience import switches


class TicketError(Exception):
    """The result is unknown: the ticket may or may not exist. Repeat the call with the same key."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def create_ticket(idempotency_key, *, tenant_id, requested_by, title, priority, assignee):
    """Create a ticket and return its ID. The same key always returns the same ticket."""
    if switches.ticket_system_down():
        raise TicketError('ticket_system_unavailable')
    try:
        with db.connect() as conn:
            conn.execute('''INSERT INTO tickets(id,idempotency_key,tenant_id,requested_by,title,priority,assignee,created_at)
                            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(idempotency_key) DO NOTHING''',
                         (f'TCK-{uuid.uuid4().hex[:8].upper()}', idempotency_key, tenant_id, requested_by, title, priority, assignee, db.utcnow()))
            return conn.execute('SELECT id FROM tickets WHERE idempotency_key=?', (idempotency_key,)).fetchone()['id']
    except sqlite3.Error as exc:
        raise TicketError('ticket_system_unavailable') from exc
