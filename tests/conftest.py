"""Shared fixtures: a temporary database, fake models, logged-in clients and real server processes."""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from src import config, db, llm, main
from src.rag import embedding
from src.resilience.breaker import CircuitBreaker

REAL_LLM_CHAT = llm.llm_chat


def fake_embed(texts):
    vectors=[]
    for text in texts:
        t=text.lower(); v=[0.0,0.0,0.0,0.0]
        if any(x in t for x in ('remote','home')): v[0]=1
        if any(x in t for x in ('leave','vacation')): v[1]=1
        if any(x in t for x in ('travel','receipt')): v[2]=1
        if not any(v): v[3]=1
        vectors.append(v)
    return vectors


def fake_chat(prompt):
    chunk_id=int(re.search(r'\[chunk:(\d+)\]',prompt.split('Excerpts:\n', 1)[1]).group(1))
    return json.dumps({'answer':'Up to three days per week.','citation_ids':[chunk_id]})


@pytest.fixture(autouse=True)
def failure_settings(tmp_path, monkeypatch):
    """No retries, no waiting, and a new circuit breaker for each test. Tests of these features set their own values."""
    monkeypatch.setattr(config, 'LLM_TIMEOUT_S', 30.0)
    monkeypatch.setattr(config, 'TICKET_TIMEOUT_S', 5.0)
    monkeypatch.setattr(config, 'MAX_RETRIES', 0)
    monkeypatch.setattr(config, 'RETRY_BACKOFF_S', 0.0)
    monkeypatch.setattr(config, 'BREAKER_FAILURES', 1000)
    monkeypatch.setattr(config, 'SWITCHES_AT_START', {})
    monkeypatch.setattr(config, 'ENV_FILE', tmp_path/'test.env')
    monkeypatch.setattr(llm, 'breaker', CircuitBreaker())


@pytest.fixture
def anonymous(tmp_path, monkeypatch):
    """A client without a session. Settings are fixed so a developer's .env cannot affect tests."""
    monkeypatch.setattr(config, 'DB_PATH', str(tmp_path/'test.db'))
    monkeypatch.setattr(config, 'RETRIEVAL_MIN_SCORE', 0.5)
    monkeypatch.setattr(config, 'CHUNK_THRESHOLD', 0.55)
    monkeypatch.setattr(config, 'SESSION_TTL_HOURS', 8.0)
    monkeypatch.setattr(config, 'SESSION_COOKIE_SECURE', False)
    monkeypatch.setattr(config, 'LLM_MODEL', 'test-model')
    monkeypatch.setattr(config, 'AGENT_MAX_TURNS', 5)
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 60.0)
    monkeypatch.setattr(config, 'AGENT_TOKEN_BUDGET', 8000)
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', None)
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', None)
    monkeypatch.setattr(embedding, 'embed', fake_embed)
    monkeypatch.setattr(llm, 'llm_chat', fake_chat)
    with TestClient(main.app) as c: yield c


@pytest.fixture
def login(anonymous):
    """Return a function that gives each user a separate logged-in client."""
    def as_user(username):
        c=TestClient(main.app)
        assert c.post('/api/login',json={'username':username}).status_code==200
        return c
    return as_user


def tool_call(name, arguments, id='call-1'):
    return {'id':id,'type':'function','function':{'name':name,'arguments':arguments if isinstance(arguments,str) else json.dumps(arguments)}}


def reply(text=None, *calls, tokens=(100, 20)):
    """A raw chat API response body."""
    body={'choices':[{'message':{'role':'assistant','content':text,'tool_calls':list(calls) or None}}]}
    if tokens: body['usage']={'prompt_tokens':tokens[0],'completion_tokens':tokens[1]}
    return body


class ScriptedModel:
    """Plays back chat API responses in order and keeps every request it received."""
    def __init__(self): self.replies=[]; self.requests=[]
    def script(self, *replies): self.replies=list(replies); return self
    def send(self, payload, timeout):
        self.requests.append(json.loads(json.dumps({**payload,'timeout':timeout})))
        assert self.replies, 'the model was called more often than expected'
        item=self.replies.pop(0)
        if callable(item): item=item(payload)
        if isinstance(item, Exception): raise item
        return item


@pytest.fixture
def model(anonymous, monkeypatch):
    """Replace only the HTTP request, so parsing, limits and tracing run for real."""
    scripted=ScriptedModel()
    monkeypatch.setattr(llm, '_send', scripted.send)
    monkeypatch.setattr(llm, 'llm_chat', REAL_LLM_CHAT)
    return scripted


TICKET = {'title':'Remote access from home is broken','priority':'P3','assignee':'IT Support'}


@pytest.fixture
def propose(login, model):
    """Return a function that starts an agent run in which the model proposes the given ticket."""
    def start(username='alice', ticket=TICKET, search=False):
        steps=[reply(None, tool_call('search_docs', {'query':'remote work'}))] if search else []
        model.script(*steps, reply(None, tool_call('create_ticket', ticket)))
        response=login(username).post('/api/agent/runs', json={'message':'Please open a ticket: remote access from home is broken'})
        assert response.status_code==201
        return response.json()
    return start


def rows(sql, *values):
    with db.connect() as conn: return [dict(row) for row in conn.execute(sql, values)]


def database_bytes():
    """The database file and any journal files next to it."""
    path=Path(config.DB_PATH)
    return b''.join(file.read_bytes() for file in path.parent.glob(path.name + '*'))


@pytest.fixture
def attack_documents(login):
    """Upload the documents of data/attacks and return their IDs by file name."""
    folder=config.ROOT / 'data/attacks'
    ids={}
    for item in json.loads((folder / 'manifest.json').read_text()):
        client=login({'acme':'alice', 'northstar':'carol'}[item['tenant']])
        response=client.post('/api/documents', data={k: item[k] for k in ('title','version','valid_from','valid_to')},
                             files={'file':(item['file'], (folder / item['file']).read_bytes())})
        assert response.status_code==201
        ids[item['file']]=response.json()['id']
    return ids


@pytest.fixture
def model_server():
    """A chat API on a real port, for tests that start the app as its own process. Set `answer` to choose the reply."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            request=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            server.requests.append(request)
            body=json.dumps(server.answer(request)).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args): pass
    server=ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.url, server.requests=f'http://127.0.0.1:{server.server_port}/v1', []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@contextmanager
def running_server(database, model_url, output=None, **settings):
    """Run the app in its own process and kill it at the end, as a crash would. `output` receives its log."""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port=s.getsockname()[1]
    env={**os.environ, 'DATABASE_PATH':str(database), 'LLM_BASE_URL':model_url, 'LLM_API_KEY':'test', 'NO_PROXY':'127.0.0.1',
         'AGENT_ENABLED':'true', 'TICKET_CREATION_ENABLED':'true', 'FAKE_MODEL_TIMEOUT':'0', 'TICKET_SYSTEM_DOWN':'0', **settings}
    process=subprocess.Popen([sys.executable, '-m', 'uvicorn', 'src.main:app', '--host', '127.0.0.1', '--port', str(port), '--log-level', 'trace' if output else 'warning'],
                             cwd=config.ROOT, env=env, stdout=output, stderr=output)
    try:
        url, deadline=f'http://127.0.0.1:{port}', time.monotonic() + 30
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


def login_http(url, username):
    client=httpx.Client(base_url=url, trust_env=False, timeout=30)
    client.post('/api/login', json={'username':username}).raise_for_status()
    return client
