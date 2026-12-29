"""Identity control: the only place that decides who is making a request.

The browser holds a random session token. User, tenant and role are looked up in
the database on every request, so nothing the client sends can change them.
"""
import hashlib
import secrets
import time
from dataclasses import dataclass

from fastapi import Cookie, Depends, HTTPException, Response

from src import config, db

SESSION_COOKIE = 'nusaskify_session'


@dataclass(frozen=True)
class User:
    username: str
    tenant_id: str
    role: str


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_token(token: str | None = Cookie(default=None, alias=SESSION_COOKIE, include_in_schema=False)):
    return token


def current_user(token: str | None = Depends(session_token)) -> User:
    """Return the user of a valid session, or stop the request with 401."""
    if token:
        with db.connect() as conn:
            row = conn.execute('''SELECT u.username, u.tenant_id, u.role FROM sessions s
                                  JOIN users u ON u.username=s.username
                                  WHERE s.token_hash=? AND s.expires_at>?''',
                               (hash_token(token), time.time())).fetchone()
        if row:
            return User(**dict(row))
    raise HTTPException(401, 'Login required')


def start_session(username, old_token, response: Response) -> User:
    """Log in a demo user (no password) and replace the client's previous session."""
    now = time.time()
    token = secrets.token_urlsafe(32)
    with db.connect() as conn:
        row = conn.execute('SELECT username, tenant_id, role FROM users WHERE username=?', (username,)).fetchone()
        if not row:
            raise HTTPException(401, 'Unknown user')
        conn.execute('DELETE FROM sessions WHERE token_hash=? OR expires_at<=?', (hash_token(old_token or ''), now))
        conn.execute('INSERT INTO sessions(token_hash,username,created_at,expires_at) VALUES(?,?,?,?)',
                     (hash_token(token), username, now, now + config.SESSION_TTL_HOURS * 3600))
    response.set_cookie(SESSION_COOKIE, token, max_age=int(config.SESSION_TTL_HOURS * 3600), path='/',
                        httponly=True, samesite='strict', secure=config.SESSION_COOKIE_SECURE)
    return User(**dict(row))


def end_session(token, response: Response):
    if token:
        with db.connect() as conn:
            conn.execute('DELETE FROM sessions WHERE token_hash=?', (hash_token(token),))
    response.delete_cookie(SESSION_COOKIE, path='/', httponly=True, samesite='strict',
                           secure=config.SESSION_COOKIE_SECURE)
