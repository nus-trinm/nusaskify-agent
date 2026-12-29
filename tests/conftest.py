"""Shared fixtures: a temporary database, fake models and logged-in clients."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from src import config, llm, main
from src.rag import embedding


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
