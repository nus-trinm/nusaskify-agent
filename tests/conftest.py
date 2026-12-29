"""Shared fixtures: a temporary database, fake models and logged-in clients."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from src import config, db, llm, main
from src.rag import embedding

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
