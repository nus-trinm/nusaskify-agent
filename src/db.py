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
        ''')
        conn.executemany('INSERT OR IGNORE INTO users(username,tenant_id,role) VALUES(?,?,?)', DEMO_USERS)


def utcnow():
    return datetime.now(timezone.utc).isoformat()
