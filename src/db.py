"""SQLite connection and schema."""
import sqlite3
from datetime import datetime, timezone

from src import config

# Demo accounts only. A real deployment would get users from SSO.
DEMO_USERS = [
    ('alice', 'acme', 'support'),
    ('bob', 'acme', 'viewer'),
    ('carol', 'northstar', 'support'),
    ('dave', 'acme', 'lead'),
]


def connect():
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    # Lets the audit log triggers also stop INSERT OR REPLACE.
    conn.execute('PRAGMA recursive_triggers=ON')
    return conn


def init_db():
    with connect() as conn:
        conn.executescript('''
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS documents (
          id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, title TEXT NOT NULL,
          version TEXT NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'active', filename TEXT NOT NULL,
          created_at TEXT NOT NULL, UNIQUE(tenant_id,title,version));
        CREATE INDEX IF NOT EXISTS doc_scope ON documents(tenant_id,status,valid_from,valid_to);
        CREATE TABLE IF NOT EXISTS chunks (
          id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
          chunk_index INTEGER NOT NULL, strategy TEXT NOT NULL, content TEXT NOT NULL,
          embedding TEXT NOT NULL, UNIQUE(document_id,strategy,chunk_index));
        CREATE INDEX IF NOT EXISTS chunk_document ON chunks(document_id,strategy);
        CREATE TABLE IF NOT EXISTS query_logs (
          id INTEGER PRIMARY KEY, tenant_id TEXT NOT NULL, question TEXT NOT NULL,
          document_ids TEXT NOT NULL, retrieved_chunk_ids TEXT NOT NULL,
          status TEXT NOT NULL, answer TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS users (
          username TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
          role TEXT NOT NULL CHECK (role IN ('viewer','support','lead')));
        CREATE TABLE IF NOT EXISTS sessions (
          token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
          created_at REAL NOT NULL, expires_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS agent_runs (
          id TEXT PRIMARY KEY, username TEXT NOT NULL, tenant_id TEXT NOT NULL,
          route TEXT NOT NULL CHECK (route IN ('rag','agent')),
          status TEXT NOT NULL CHECK (status IN ('running','waiting_approval','completed','rejected','escalated','failed')),
          reason TEXT, model TEXT NOT NULL, prompt_version TEXT NOT NULL, message_length INTEGER NOT NULL,
          proposal TEXT, source_chunk_ids TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, finished_at TEXT);
        CREATE TABLE IF NOT EXISTS trace_steps (
          run_id TEXT NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE, step INTEGER NOT NULL,
          type TEXT NOT NULL CHECK (type IN ('model','retrieval','tool','approval','guardrail')),
          name TEXT NOT NULL, latency_ms REAL NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
          tokens_estimated INTEGER NOT NULL DEFAULT 0, cost REAL, chunk_ids TEXT NOT NULL DEFAULT '[]',
          error TEXT, summary TEXT NOT NULL DEFAULT '', PRIMARY KEY (run_id, step));
        CREATE TABLE IF NOT EXISTS approvals (
          run_id TEXT PRIMARY KEY REFERENCES agent_runs(id), requested_by TEXT NOT NULL, requested_at TEXT NOT NULL,
          decision TEXT CHECK (decision IN ('approved','rejected')), decided_by TEXT, decided_at TEXT, ticket_id TEXT);
        CREATE TABLE IF NOT EXISTS tickets (
          id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE, tenant_id TEXT NOT NULL, requested_by TEXT NOT NULL,
          title TEXT NOT NULL, priority TEXT NOT NULL, assignee TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit_log (
          id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, tenant_id TEXT NOT NULL,
          run_id TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS audit_run ON audit_log(run_id);
        CREATE TRIGGER IF NOT EXISTS audit_log_no_update BEFORE UPDATE ON audit_log
          BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS audit_log_no_delete BEFORE DELETE ON audit_log
          BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
        ''')
        conn.executemany('INSERT OR IGNORE INTO users(username,tenant_id,role) VALUES(?,?,?)', DEMO_USERS)


def utcnow():
    return datetime.now(timezone.utc).isoformat()
