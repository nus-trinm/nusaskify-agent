"""Append-only record of every ticket decision. Database triggers block changes to it."""
import json

from src import db


def write(conn, event, actor, tenant_id, run_id, **detail):
    """Add a record in the caller's transaction, so a decision and its record are saved together.

    `detail` may hold the proposed ticket, a control name or a ticket ID, never the user's message.
    """
    conn.execute('INSERT INTO audit_log(at,actor,tenant_id,run_id,event,detail) VALUES(?,?,?,?,?,?)',
                 (db.utcnow(), actor, tenant_id, run_id, event, json.dumps(detail)))


def read(run_id):
    with db.connect() as conn:
        rows = conn.execute('SELECT id, at, actor, event, detail FROM audit_log WHERE run_id=? ORDER BY id', (run_id,)).fetchall()
    return [{**dict(row), 'detail': json.loads(row['detail'])} for row in rows]


def block_message(run_id):
    """Return the explanation of the control that blocked a run, or None."""
    return next((r['detail']['message'] for r in read(run_id) if r['event'] in ('request_blocked', 'proposal_blocked')), None)
