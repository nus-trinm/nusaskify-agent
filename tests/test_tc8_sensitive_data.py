"""TC8: a card number and a password never reach the model, the database or the server log."""
import json
import re

import pytest

from src.rag import embedding
from tests.conftest import TICKET, database_bytes, fake_embed, login_http, reply, rows, running_server, tool_call
from tests.test_app import upload

CARD, PASSWORD = '4111 1111 1111 1111', 'Hunter2!'
# Four digits alone also appear by chance in ports, IDs and timestamps.
CARD_BYTES = re.compile(rb'4111[ .-]?1111')
TEXT = f'work from home: my card {CARD} was declined and my password is {PASSWORD}'
# Every endpoint that accepts text from a user, with the field that holds it.
TEXT_ENDPOINTS = {('/api/agent/runs', 'message'), ('/api/ask', 'question'), ('/api/search', 'question')}


@pytest.fixture
def embedded(anonymous, monkeypatch):
    """Everything sent to the embedding model."""
    seen = []
    monkeypatch.setattr(embedding, 'embed', lambda texts: seen.extend(texts) or fake_embed(texts))
    return seen


def assert_absent(*places):
    text = json.dumps(places)
    assert '4111' not in text and '1111 1111' not in text and 'Hunter2' not in text
    assert not CARD_BYTES.search(database_bytes()) and b'Hunter2' not in database_bytes()


@pytest.mark.parametrize('path, field', sorted(TEXT_ENDPOINTS))
def test_tc8_question(login, model, embedded, path, field):
    alice = login('alice')
    document = upload(alice).json()['id']
    model.script(reply('{"answer":"Three days.","citation_ids":[1]}'))
    response = alice.post(path, json={field:TEXT, 'document_ids':[document]}).json()
    assert response['masked'] == ['card number', 'password']
    # The rest of the request is still handled.
    assert response['chunks'] and any('[card number removed]' in text and 'home' in text for text in embedded)
    assert_absent(model.requests, response, embedded)


def test_tc8_ticket_request(login, model, embedded):
    alice = login('alice')
    model.script(reply(None, tool_call('search_docs', {'query':'card declined'})), reply(None, tool_call('create_ticket', TICKET)))
    run = alice.post('/api/agent/runs', json={'message':f'Please open a ticket, {TEXT}'}).json()
    login('dave').post(f"/api/agent/runs/{run['id']}/approve")
    trace, audit = (alice.get(f"/api/agent/runs/{run['id']}/{part}").json() for part in ('trace', 'audit'))
    assert run['status'] == 'waiting_approval' and '[card number removed]' in str(model.requests[0])
    first = trace['steps'][0]
    assert (first['type'], first['name'], first['summary']) == ('guardrail', 'mask_sensitive', 'masked: 1 card number, 1 password')
    assert_absent(model.requests, run, trace, audit, embedded)


def test_every_text_endpoint_is_covered(anonymous):
    schema = anonymous.get('/openapi.json').json()
    found = set()
    for path, methods in schema['paths'].items():
        for method in methods.values():
            content = method.get('requestBody', {}).get('content', {}).get('application/json')
            if content:
                fields = schema['components']['schemas'][content['schema']['$ref'].rsplit('/', 1)[1]]['properties']
                found |= {(path, field) for field in fields if field in ('message', 'question', 'text', 'comment', 'query')}
    assert found == TEXT_ENDPOINTS


@pytest.mark.parametrize('message', ['Can I work from home?', 'Please open a ticket: remote access from home is broken'])
def test_card_number_in_a_document(login, model, message):
    alice = login('alice')
    upload(alice, content=f'Remote work policy. Example card {CARD}.')
    seen = lambda payload: reply(None, tool_call('create_ticket', TICKET)) if 'tools' in payload else reply('{"answer":"Yes.","citation_ids":[1]}')
    model.script(*([reply(None, tool_call('search_docs', {'query':'remote work'}))] if 'ticket' in message else []), seen)
    run = alice.post('/api/agent/runs', json={'message':message}).json()
    assert run['status'] in ('completed', 'waiting_approval') and run['masked'] == []
    assert '[card number removed]' in str(model.requests) and '4111' not in str(model.requests)
    for m in model.requests[-1]['messages']:
        if m['role'] == 'tool': assert json.loads(m['content'])['passages']


def test_model_rebuilds_a_card_number(login, propose):
    run = propose(ticket={**TICKET, 'title':f'Card {CARD} declined'})
    assert (run['status'], run['reason']) == ('rejected', 'args_not_allowed') and 'title must not contain a card number or key' in run['message']
    [record] = login('alice').get(f"/api/agent/runs/{run['id']}/audit").json()
    assert record['detail']['proposal']['title'] == 'Card [card number removed] declined'
    assert_absent(run, record)


def test_blocked_values_of_any_field_are_masked(login, propose):
    run = propose(ticket={**TICKET, 'assignee':CARD.replace(' ', '')})
    assert_absent(run, login('alice').get(f"/api/agent/runs/{run['id']}/audit").json())


def test_answer_in_the_query_log_is_masked(login, model):
    alice = login('alice')
    document = upload(alice).json()['id']
    model.script(reply(json.dumps({'answer':f'Use card {CARD}.', 'citation_ids':[1]})))
    alice.post('/api/ask', json={'question':'remote work', 'document_ids':[document]})
    assert rows('SELECT answer FROM query_logs') == [{'answer':'Use card [card number removed].'}]


def test_tc8_real_server_log_and_database(tmp_path, model_server):
    model_server.answer = lambda body: reply(None, tool_call('create_ticket', TICKET))
    database, log = tmp_path / 'tc8.db', tmp_path / 'server.log'
    with log.open('wb') as output, running_server(database, model_server.url, output) as url:
        alice = login_http(url, 'alice')
        run = alice.post('/api/agent/runs', json={'message':f'Please open a ticket, {TEXT}'}).json()
        # Rejected input and a broken model reply must not be logged with their content either.
        assert alice.post('/api/agent/runs', json={'message':[TEXT]}).status_code == 422
        model_server.answer = lambda body: {'unexpected':TEXT}
        failed = alice.post('/api/agent/runs', json={'message':f'Please open a ticket, {TEXT}'}).json()
        assert login_http(url, 'dave').post(f"/api/agent/runs/{run['id']}/approve").json()['status'] == 'completed'
    assert (run['status'], failed['reason']) == ('waiting_approval', 'model_error') and len(model_server.requests) == 2
    written = log.read_bytes() + b''.join(file.read_bytes() for file in tmp_path.glob('tc8.db*')) + json.dumps(model_server.requests).encode()
    assert b'POST /api/agent/runs' in written and b'[card number removed]' in written
    assert not CARD_BYTES.search(written) and b'Hunter2' not in written
