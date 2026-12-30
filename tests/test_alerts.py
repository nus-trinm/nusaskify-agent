"""The two alert checks fire when they should and stay silent otherwise."""
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from scripts import check_alerts
from src import config, db
from src.rag import retrieval
from tests.conftest import reply, rows
from tests.test_app import upload

NOW = datetime(2026, 6, 15, 12, 0, tzinfo=timezone.utc)
LEAK, COST = (description for description, _ in check_alerts.load_alerts())


@pytest.fixture
def alerts(anonymous):
    """Return the lines of the alerts that fire."""
    def check(now=NOW):
        lines = []
        quiet = check_alerts.check(config.DB_PATH, now.isoformat(), lines.append)
        assert quiet == (not any(line.startswith('ALERT') for line in lines)) and len([l for l in lines if not l.startswith(' ')]) == 2
        return [line for line in lines if not line.startswith('ok')]
    return check


def insert(table, **values):
    with db.connect() as conn:
        return conn.execute(f"INSERT INTO {table}({','.join(values)}) VALUES({','.join('?' * len(values))})", list(values.values())).lastrowid


def add_run(at, tenant='acme', cost=None, tokens=100, chunk_ids=(), sources=()):
    id = str(uuid.uuid4())
    insert('agent_runs', id=id, username='alice', tenant_id=tenant, route='rag', status='completed', model='m', prompt_version='v', message_length=1, source_chunk_ids=json.dumps(sources), created_at=at.isoformat())
    insert('trace_steps', run_id=id, step=1, type='retrieval', name='search', latency_ms=1, chunk_ids=json.dumps(chunk_ids))
    insert('trace_steps', run_id=id, step=2, type='model', name='m', latency_ms=1, input_tokens=tokens, output_tokens=tokens, cost=cost)
    return id


def add_chunk(tenant, uploaded):
    document = insert('documents', tenant_id=tenant, title=f'{tenant} {uuid.uuid4()}', version='1', valid_from='2020-01-01', valid_to='2099-01-01', filename='x', created_at=uploaded.isoformat())
    return insert('chunks', document_id=document, chunk_index=0, strategy='semantic', content='SECRET TEXT', embedding='[]')


def hours(n): return timedelta(hours=n)


# --- passages of another tenant

@pytest.mark.parametrize('place', ['chunk_ids', 'sources'])
def test_leak_in_a_run(alerts, place):
    own, foreign = add_chunk('acme', NOW - hours(48)), add_chunk('northstar', NOW - hours(48))
    add_run(NOW - hours(1), cost=0.1, **{place:[own]})
    assert alerts() == []
    id = add_run(NOW - hours(2), cost=0.1, **{place:[own, foreign]})
    title, detail = alerts()
    assert title == f'ALERT {LEAK}' and f'request={id}' in detail and f'passage_id={foreign}, passage_tenant=northstar' in detail and 'SECRET' not in detail


def test_leak_in_a_direct_query(alerts):
    foreign = add_chunk('acme', NOW - hours(48))
    insert('query_logs', tenant_id='northstar', question='SECRET', document_ids='[]', retrieved_chunk_ids=json.dumps([foreign]), status='search', answer='', created_at=(NOW - hours(3)).isoformat())
    title, detail = alerts()
    assert title == f'ALERT {LEAK}' and 'source=query' in detail and 'request_tenant=northstar' in detail and 'SECRET' not in detail


def test_reused_or_old_passage_ids_do_not_fire(alerts):
    add_run(NOW - hours(2), cost=0.1, chunk_ids=[add_chunk('northstar', NOW - hours(1)), 9999])
    add_run(NOW - hours(25), cost=0.1, chunk_ids=[add_chunk('northstar', NOW - hours(48))])
    assert alerts() == []


@pytest.mark.parametrize('path, body', [('/api/search', {'question':'my password is Hunter2!, remote'}), ('/api/ask', {'question':'remote'}), ('/api/agent/runs', {'message':'remote'})])
def test_every_endpoint_is_covered(alerts, login, model, monkeypatch, path, body):
    """Remove the tenant filter: the alert must notice the leak wherever it happens."""
    monkeypatch.setattr(config, 'LLM_PRICE_INPUT_PER_1M', 1.0)
    monkeypatch.setattr(config, 'LLM_PRICE_OUTPUT_PER_1M', 1.0)
    alice, foreign = login('alice'), upload(login('carol')).json()['id']
    upload(alice)
    real = retrieval.retrieve
    def ask():
        model.script(lambda payload: reply(json.dumps({'answer':'x', 'citation_ids':[int(payload['messages'][0]['content'].split('Excerpts:\n[chunk:')[1].split(']')[0])]})))
        assert alice.post(path, json=body if path == '/api/agent/runs' else {**body, 'document_ids':[2]}).status_code < 300
    ask()
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    assert alerts(now) == []
    monkeypatch.setattr(retrieval, 'retrieve', lambda tenant, query: real('northstar', retrieval.SearchQuery(query.question, [foreign])))
    ask()
    assert alerts(now + timedelta(seconds=5))[0] == f'ALERT {LEAK}'


def test_search_log_holds_no_question(login):
    alice = login('alice')
    id = upload(alice).json()['id']
    chunks = alice.post('/api/search', json={'question':'remote work', 'document_ids':[id]}).json()['chunks']
    [row] = rows('SELECT tenant_id, question, status, answer, retrieved_chunk_ids FROM query_logs')
    assert row == {'tenant_id':'acme', 'question':'', 'status':'search', 'answer':'', 'retrieved_chunk_ids':json.dumps([c['id'] for c in chunks])}


# --- cost

def usual(*costs):
    for i, cost in enumerate(costs): add_run(NOW - hours(5 + 10 * i), cost=cost)


@pytest.mark.parametrize('last, fires', [(0.25, True), (0.19, False), (0.05, False)])
def test_cost_jump(alerts, last, fires):
    usual(0.05, 0.10, 0.15)
    add_run(NOW - timedelta(minutes=50), cost=last - 0.01)
    add_run(NOW - timedelta(minutes=5), cost=0.01)
    found = alerts()
    assert bool(found) == fires
    if fires: assert found == [f'ALERT {COST}', '      problem=cost jump, last_hour_usd=0.25, usual_usd=0.1, usual_hours=3']


def test_too_little_history(alerts):
    usual(0.1, 0.1)
    add_run(NOW, cost=9)
    assert alerts() == []


def test_history_older_than_a_week_does_not_count(alerts):
    for days in (8, 9, 10): add_run(NOW - timedelta(days=days), cost=0.1)
    add_run(NOW, cost=9)
    assert alerts() == []


def test_missing_prices_are_reported(alerts):
    usual(0.1, 0.1, 0.1)
    add_run(NOW, cost=None)
    assert alerts()[1].startswith('      problem=cannot be judged: LLM_PRICE_* is not set')


def test_unknown_costs_are_not_zero(alerts):
    """Hours without a price, and calls that timed out, do not lower the usual cost."""
    usual(0.1, 0.1, 0.1)
    for i in range(20): add_run(NOW - hours(40 + i), cost=None, tokens=100 if i % 2 else None)
    add_run(NOW, cost=0.15)
    add_run(NOW, cost=None, tokens=None)
    assert alerts() == []


def test_hours_with_a_partly_unknown_cost_are_left_out(alerts):
    usual(0.1, 0.1, 0.1)
    for i in range(3):
        add_run(NOW - hours(50 + 10 * i), cost=0.001)
        add_run(NOW - hours(50 + 10 * i), cost=None)
    add_run(NOW, cost=0.15)
    assert alerts() == []


def test_hours_with_an_unknown_cost_are_no_history(alerts):
    usual(0.1, 0.1)
    for i in range(5): add_run(NOW - hours(50 + 10 * i), cost=None, tokens=None)
    add_run(NOW, cost=9)
    assert alerts() == []


def test_database_is_only_read_and_must_exist(tmp_path):
    with pytest.raises(SystemExit, match='No database'): check_alerts.check(tmp_path / 'missing.db')
    assert not (tmp_path / 'missing.db').exists()
