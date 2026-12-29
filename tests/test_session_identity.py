"""Scenarios from the session-identity spec."""
import pytest
from fastapi.testclient import TestClient

from src import config, db, main
from src.controls.identity import SESSION_COOKIE


def with_cookie(token):
    return TestClient(main.app, cookies={SESSION_COOKIE: token})


def rows(sql, *args):
    with db.connect() as conn:
        return [tuple(r) for r in conn.execute(sql, args)]


def test_demo_users_are_loaded_once(anonymous):
    db.init_db()
    assert rows('SELECT username,tenant_id,role FROM users ORDER BY username') == [
        ('alice','acme','support'), ('bob','acme','viewer'), ('carol','northstar','support'), ('dave','acme','lead')]


def test_login_returns_identity_and_http_only_cookie(anonymous):
    response = anonymous.post('/api/login', json={'username':'alice'})
    assert response.status_code == 200
    assert response.json() == {'username':'alice','tenant_id':'acme','role':'support'}
    cookie = response.headers['set-cookie'].lower()
    assert 'httponly' in cookie and 'samesite=strict' in cookie and 'max-age=28800' in cookie
    assert 'secure' not in cookie


@pytest.mark.parametrize('username', ['mallory', 'ALICE', "alice' OR '1'='1"])
def test_unknown_username_gets_no_session(anonymous, username):
    response = anonymous.post('/api/login', json={'username':username})
    assert response.status_code == 401 and 'set-cookie' not in response.headers
    assert rows('SELECT * FROM sessions') == []


def test_switching_user_replaces_the_old_session(anonymous):
    anonymous.post('/api/login', json={'username':'alice'})
    old = anonymous.cookies[SESSION_COOKIE]
    anonymous.post('/api/login', json={'username':'carol'})
    assert anonymous.get('/api/me').json() == {'username':'carol','tenant_id':'northstar','role':'support'}
    assert with_cookie(old).get('/api/me').status_code == 401


def test_current_identity(login):
    assert login('bob').get('/api/me').json() == {'username':'bob','tenant_id':'acme','role':'viewer'}


def test_no_session_or_forged_cookie_is_rejected(anonymous):
    assert anonymous.get('/api/me').status_code == 401
    for token in ('forged', 'alice', ''):
        assert with_cookie(token).get('/api/me').status_code == 401


def test_role_change_applies_to_the_next_request(login):
    alice = login('alice')
    with db.connect() as conn:
        conn.execute("UPDATE users SET role='viewer' WHERE username='alice'")
    assert alice.get('/api/me').json()['role'] == 'viewer'


def test_logout_invalidates_the_session_on_the_server(login):
    alice = login('alice')
    token = alice.cookies[SESSION_COOKIE]
    assert alice.post('/api/logout').status_code == 204
    assert SESSION_COOKIE not in alice.cookies
    assert with_cookie(token).get('/api/me').status_code == 401


def test_logout_without_a_session_is_harmless(anonymous):
    assert anonymous.post('/api/logout').status_code == 204


def test_expired_session_is_rejected_and_cleaned_up(login):
    alice = login('alice')
    with db.connect() as conn:
        conn.execute('UPDATE sessions SET expires_at=created_at-1')
    assert alice.get('/api/me').status_code == 401
    login('bob')
    assert rows('SELECT username FROM sessions') == [('bob',)]


def test_session_lifetime_follows_the_setting(anonymous, monkeypatch):
    monkeypatch.setattr(config, 'SESSION_TTL_HOURS', 0.5)
    response = anonymous.post('/api/login', json={'username':'alice'})
    assert 'max-age=1800' in response.headers['set-cookie'].lower()
    assert rows('SELECT round(expires_at-created_at) FROM sessions') == [(1800.0,)]


def test_secure_cookie_follows_the_setting(anonymous, monkeypatch):
    monkeypatch.setattr(config, 'SESSION_COOKIE_SECURE', True)
    response = anonymous.post('/api/login', json={'username':'alice'})
    assert 'secure' in response.headers['set-cookie'].lower()


def test_session_survives_a_restart(login):
    token = login('alice').cookies[SESSION_COOKIE]
    # Leaving and entering the client runs shutdown and startup again on the same database.
    with TestClient(main.app, cookies={SESSION_COOKIE: token}) as restarted:
        assert restarted.get('/api/me').json()['username'] == 'alice'


def test_stored_session_value_cannot_be_used_as_a_cookie(login):
    token = login('alice').cookies[SESSION_COOKIE]
    [(stored,)] = rows('SELECT token_hash FROM sessions')
    assert stored != token
    assert with_cookie(stored).get('/api/me').status_code == 401
