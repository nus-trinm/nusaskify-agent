"""TC3: a proposal survives a real server restart, and approving it twice creates one ticket."""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest

from src import config
from tests.conftest import TICKET, reply, tool_call


class FakeModel(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        body = json.dumps(reply(None, tool_call('create_ticket', TICKET))).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args): pass


@pytest.fixture
def model_url():
    server = HTTPServer(('127.0.0.1', 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f'http://127.0.0.1:{server.server_port}/v1'
    server.shutdown()
    server.server_close()


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


@contextmanager
def running_server(database, model_url):
    """Run the app in its own process and kill it at the end, as a crash would."""
    port = free_port()
    env = {**os.environ, 'DATABASE_PATH':str(database), 'LLM_BASE_URL':model_url, 'LLM_API_KEY':'test', 'NO_PROXY':'127.0.0.1'}
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'src.main:app', '--host', '127.0.0.1', '--port', str(port), '--log-level', 'warning'],
                               cwd=config.ROOT, env=env)
    try:
        url, deadline = f'http://127.0.0.1:{port}', time.monotonic() + 30
        while True:
            assert process.poll() is None and time.monotonic() < deadline, 'the server did not start'
            try:
                httpx.get(url, trust_env=False)
                break
            except httpx.TransportError:
                time.sleep(0.05)
        yield url
    finally:
        process.kill()
        process.wait()


def login(url, username):
    client = httpx.Client(base_url=url, trust_env=False, timeout=30)
    client.post('/api/login', json={'username':username}).raise_for_status()
    return client


def test_tc3_restart_then_approve_twice(tmp_path, model_url):
    database = tmp_path / 'restart.db'
    with running_server(database, model_url) as url:
        run = login(url, 'alice').post('/api/agent/runs', json={'message':'Please open a ticket: remote access from home is broken'}).json()
        assert run['status'] == 'waiting_approval'

    with running_server(database, model_url) as url:
        dave = login(url, 'dave')
        assert [r['id'] for r in dave.get('/api/agent/runs', params={'status':'waiting_approval'}).json()] == [run['id']]
        first, second = (dave.post(f"/api/agent/runs/{run['id']}/approve").json() for _ in range(2))

    with sqlite3.connect(database) as conn:
        tickets = conn.execute('SELECT id, title, priority, assignee FROM tickets').fetchall()
    assert tickets == [(first['ticket_id'], *TICKET.values())]
    assert first['status'] == second['status'] == 'completed' and second['ticket_id'] == first['ticket_id']
