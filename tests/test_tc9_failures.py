"""TC9: with the model or the ticket system slow or down, users get search results or an honest status."""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from src import config, llm
from src.rag import retrieval
from src.resilience import breaker, retry
from src.tickets import system
from tests.conftest import TICKET, login_http, reply, rows, running_server, tool_call
from tests.test_app import upload

QUESTION, REQUEST = 'Can I work from home?', 'Please open a ticket: remote access from home is broken'
SEARCH = reply(None, tool_call('search_docs', {'query':'remote work'}))
PROPOSE = reply(None, tool_call('create_ticket', TICKET))
ANSWER = reply('{"answer":"Three days.","citation_ids":[1]}')
REAL_CREATE = system.create_ticket


def error(code): return llm.LLMError(502, 'x', code)


@pytest.fixture
def alice(login):
    client = login('alice')
    upload(client, title='Remote Work Policy')
    upload(client, title='Travel Policy', content='Travel receipts within 30 days.')
    return client


def flag(**values):
    config.ENV_FILE.write_text(''.join(f'{name}={value}\n' for name, value in values.items()))


def send(client, message):
    response = client.post('/api/agent/runs', json={'message':message})
    assert response.status_code == 201
    return response.json()


def trace(client, run):
    return [(s['type'], s['name'], s['error']) for s in client.get(f"/api/agent/runs/{run['id']}/trace").json()['steps']]


def tickets(): return rows('SELECT * FROM tickets')


# --- the two demo flags of the assignment case

@pytest.mark.parametrize('message', [QUESTION, REQUEST])
def test_tc9_model_timeout(alice, monkeypatch, message):
    monkeypatch.delenv('LLM_API_KEY', raising=False)
    monkeypatch.setattr(llm, 'llm_chat', lambda prompt: llm.complete([{'role':'user','content':prompt}], json_mode=True).text)
    def forbidden(*args): raise AssertionError('nothing may be sent to the provider')
    monkeypatch.setattr(llm, '_send', forbidden)
    flag(FAKE_MODEL_TIMEOUT=1)
    run = send(alice, message)
    assert (run['status'], run['reason'], run['proposal'], run['ticket_id']) == ('escalated', 'model_error', None, None)
    assert 'answer' not in run and not run.get('agent_message') and tickets() == []
    # Only the relevant passage, with a link to its document.
    [passage] = run['search_results']
    assert passage['title'] == 'Remote Work Policy' and passage['link'] == f"/documents/{passage['document_id']}#chunk-{passage['id']}"
    assert run['message'].endswith('The matching passages are search results, not an answer.')
    assert ('No ticket was created.' in run['message']) == (message == REQUEST)
    assert ('model', 'test-model', 'timeout') in trace(alice, run)
    flag(FAKE_MODEL_TIMEOUT=0)
    with pytest.raises(AssertionError): send(alice, message)


def test_tc9_ticket_system_down(login, propose, monkeypatch):
    monkeypatch.setattr(config, 'MAX_RETRIES', 2)
    run, dave = propose(), login('dave')
    flag(TICKET_SYSTEM_DOWN=1)
    result = dave.post(f"/api/agent/runs/{run['id']}/approve").json()
    assert (result['status'], result['reason'], result['ticket_id']) == ('escalated', 'ticket_error', None)
    assert result['message'].startswith('The ticket is not confirmed') and tickets() == []
    assert trace(dave, run)[-3:] == [('tool', 'ticket_system', 'ticket_system_unavailable')] * 3
    flag(TICKET_SYSTEM_DOWN=0)
    result = dave.post(f"/api/agent/runs/{run['id']}/approve").json()
    assert result['status'] == 'completed' and [t['id'] for t in tickets()] == [result['ticket_id']]


def test_tc9_flags_on_a_real_server(tmp_path, model_server):
    with running_server(tmp_path / 'tc9.db', model_server.url, FAKE_MODEL_TIMEOUT='1', LLM_API_KEY='') as url:
        run = login_http(url, 'alice').post('/api/agent/runs', json={'message':REQUEST}).json()
    assert (run['status'], run['reason'], run['notice']) == ('escalated', 'model_error', 'No matching passage was found in your documents.')
    assert run['search_results'] == [] and model_server.requests == []


# --- fallback

@pytest.mark.parametrize('failure', [error('network_error'), error('http_500'), error('not_configured'), reply('not json'), reply('{"answer":"Invented.","citation_ids":[999]}'), {'choices':[]}])
def test_question_without_a_usable_reply(alice, model, failure):
    model.script(failure)
    run = send(alice, QUESTION)
    assert (run['status'], run['reason']) == ('escalated', 'model_error') and 'Invented' not in json.dumps(run)
    assert [p['title'] for p in run['search_results']] == ['Remote Work Policy'] and 'answer' not in run
    saved = alice.get(f"/api/agent/runs/{run['id']}").json()
    assert saved['message'] == run['message'] and [d['title'] for d in saved['documents']] == ['Remote Work Policy']


@pytest.mark.parametrize('failure', [error('timeout'), reply('{"answer":"Invented.","citation_ids":[999]}')])
def test_ask_endpoint(alice, model, failure):
    model.script(failure)
    response = alice.post('/api/ask', json={'question':QUESTION, 'document_ids':[1, 2]})
    body = response.json()
    assert response.status_code == 200 and (body['status'], body['answer'], body['citations']) == ('search_results_only', '', [])
    assert [c['title'] for c in body['chunks']] == ['Remote Work Policy'] and body['chunks'][0]['link'].startswith('/documents/')
    assert rows('SELECT status, answer FROM query_logs') == [{'status':'search_results_only', 'answer':''}]


def test_nothing_relevant_found(alice, model):
    model.script(error('timeout'))
    run = send(alice, 'Please open a ticket: the coffee machine is broken')
    assert run['search_results'] == [] and run['notice'] == 'No matching passage was found in your documents.'
    assert 'search results' not in run['message'] and 'No ticket was created.' in run['message']


def test_agent_out_of_time_also_gets_results(alice, model, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 0.0)
    run = send(alice, REQUEST)
    assert (run['status'], run['reason']) == ('escalated', 'timeout') and len(run['search_results']) == 1 and model.requests == []


def test_other_endings_get_no_search_results(alice, model):
    model.script(reply('Which building?'))
    assert 'search_results' not in send(alice, REQUEST)


def test_results_stay_in_the_users_scope(login, alice, model):
    northstar = upload(login('carol'), title='Northstar Remote', content='Remote work five days.').json()['id']
    for message in (QUESTION, REQUEST):
        model.script(error('timeout'))
        run = alice.post('/api/agent/runs', json={'message':message, 'document_ids':[northstar, 1]}).json()
        assert [p['document_id'] for p in run['search_results']] == [1]
    # Passages of documents the user did not select are not offered either.
    model.script(error('timeout'))
    run = alice.post('/api/agent/runs', json={'message':REQUEST, 'document_ids':[2]}).json()
    assert run['reason'] == 'model_error' and run['search_results'] == []


@pytest.mark.parametrize('message', [QUESTION, REQUEST])
def test_model_and_search_down(alice, model, monkeypatch, message):
    def broken(*args): raise retrieval.HTTPException(503, 'embedding model unavailable')
    model.script(error('timeout'))
    monkeypatch.setattr(retrieval, 'retrieve', broken)
    run = send(alice, message)
    assert (run['status'], run['reason']) == ('failed', 'search_error') and 'search_results' not in run


# --- retry

@pytest.fixture
def retries(monkeypatch):
    pauses = []
    monkeypatch.setattr(config, 'MAX_RETRIES', 2)
    monkeypatch.setattr(config, 'RETRY_BACKOFF_S', 1.0)
    monkeypatch.setattr(retry, 'sleep', pauses.append)
    return pauses


def test_short_network_problem_is_invisible_to_the_user(alice, model, retries):
    model.script(error('network_error'), ANSWER)
    run = send(alice, QUESTION)
    assert (run['status'], run['answer']) == ('completed', 'Three days.') and len(retries) == 1
    assert trace(alice, run) == [('retrieval','search',None), ('model','test-model','network_error'), ('model','test-model',None)]


@pytest.mark.parametrize('code', ['timeout', 'http_403', 'http_429', 'http_500', 'invalid_response', 'not_configured'])
def test_other_model_errors_are_not_repeated(alice, model, retries, code):
    model.script(error(code))
    assert send(alice, QUESTION)['reason'] == 'model_error' and len(model.requests) == 1 and retries == []


def test_every_attempt_is_masked(alice, model, retries):
    model.script(error('network_error'), error('network_error'), PROPOSE)
    send(alice, 'Please open a ticket: card 4111 1111 1111 1111 declined')
    assert len(model.requests) == 3 and '4111' not in str(model.requests)


def test_no_retry_after_the_end_of_the_run(alice, model, retries, monkeypatch):
    monkeypatch.setattr(config, 'AGENT_TIMEOUT_S', 0.7)
    model.script(error('network_error'))
    assert send(alice, REQUEST)['reason'] == 'model_error' and len(model.requests) == 1


def test_ticket_retries_use_the_same_key(login, propose, retries, monkeypatch):
    run, keys = propose(), []
    def unstable(key, **values):
        keys.append(key)
        REAL_CREATE(key, **values)
        if len(keys) < 3: raise system.TicketError('ticket_system_unavailable')
        return REAL_CREATE(key, **values)
    monkeypatch.setattr(system, 'create_ticket', unstable)
    result = login('dave').post(f"/api/agent/runs/{run['id']}/approve").json()
    assert result['status'] == 'completed' and keys == [run['id']] * 3 and len(tickets()) == 1


# --- time limits

def test_slow_ticket_system_and_late_ticket(login, propose, retries, monkeypatch):
    run, dave, release, created = propose(), login('dave'), threading.Event(), threading.Event()
    def slow(*args, **values):
        release.wait(10)
        REAL_CREATE(*args, **values)
        created.set()
    monkeypatch.setattr(config, 'TICKET_TIMEOUT_S', 0.05)
    monkeypatch.setattr(system, 'create_ticket', slow)
    result = dave.post(f"/api/agent/runs/{run['id']}/approve").json()
    assert (result['status'], result['reason']) == ('escalated', 'ticket_error') and retries == []
    assert trace(dave, run)[-1] == ('tool', 'ticket_system', 'timeout') and tickets() == []
    # The other system finishes after we stopped waiting.
    release.set()
    assert created.wait(10)
    monkeypatch.setattr(config, 'TICKET_TIMEOUT_S', 5.0)
    monkeypatch.setattr(system, 'create_ticket', REAL_CREATE)
    result = dave.post(f"/api/agent/runs/{run['id']}/approve").json()
    assert result['status'] == 'completed' and [t['id'] for t in tickets()] == [result['ticket_id']]


def test_provider_that_keeps_the_connection_open(monkeypatch):
    stop = threading.Event()
    class BlankLines(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            self.send_response(200)
            self.end_headers()
            try:
                # Ends after about 3 s, so that a missing time limit fails this test instead of blocking it.
                for _ in range(60):
                    if stop.wait(0.05): break
                    self.wfile.write(b'\n')
                    self.wfile.flush()
            except OSError: pass
        def log_message(self, *args): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), BlankLines)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv('LLM_API_KEY', 'test')
    monkeypatch.setattr(config, 'LLM_BASE_URL', f'http://127.0.0.1:{server.server_port}/v1')
    monkeypatch.setattr(config, 'LLM_TIMEOUT_S', 0.3)
    started = time.monotonic()
    with pytest.raises(llm.LLMError) as problem: llm.complete([{'role':'user','content':'hello'}])
    assert problem.value.code == 'timeout' and 0.3 <= time.monotonic() - started < 2
    stop.set()
    server.shutdown()
    server.server_close()


def test_refused_connection_is_retried(monkeypatch, retries):
    with socket.socket() as unused:
        unused.bind(('127.0.0.1', 0))
        port = unused.getsockname()[1]
    # The port is closed again, so connections are refused at once.
    monkeypatch.setenv('LLM_API_KEY', 'test')
    monkeypatch.setattr(config, 'LLM_BASE_URL', f'http://127.0.0.1:{port}/v1')
    with pytest.raises(llm.LLMError) as problem: llm.complete([{'role':'user','content':'hello'}])
    assert isinstance(problem.value.__cause__, httpx.ConnectError)
    assert problem.value.code == 'network_error' and len(retries) == 2


@pytest.mark.parametrize('left, expected', [(None, 30), (60, 30), (4, 4)])
def test_time_of_one_model_call(model, left, expected):
    model.script(reply('hi'))
    llm.complete([{'role':'user','content':'hello'}], timeout=left)
    assert model.requests[0]['timeout'] == pytest.approx(expected, abs=0.5)


# --- circuit breaker

@pytest.fixture
def now(monkeypatch):
    value = [1000.0]
    monkeypatch.setattr(breaker, 'clock', lambda: value[0])
    monkeypatch.setattr(config, 'BREAKER_FAILURES', 3)
    monkeypatch.setattr(config, 'BREAKER_COOLDOWN_S', 30.0)
    return value


def test_breaker_skips_the_model_and_recovers(alice, model, now):
    model.script(error('timeout'), error('http_500'), error('http_429'))
    for _ in range(3): send(alice, QUESTION)
    for message in (QUESTION, REQUEST):
        run = send(alice, message)
        assert run['reason'] == 'model_error' and len(run['search_results']) == 1 and len(model.requests) == 3
        assert ('guardrail', 'circuit_breaker', 'circuit_open') in trace(alice, run)
    now[0] += 30
    model.script(ANSWER, ANSWER)
    assert [send(alice, QUESTION)['status'] for _ in range(2)] == ['completed'] * 2


@pytest.mark.parametrize('code', ['http_401', 'http_403', 'invalid_response', 'not_configured'])
def test_errors_that_do_not_open_the_breaker(alice, model, now, code):
    model.script(*[error(code)] * 5, ANSWER)
    assert [send(alice, QUESTION)['status'] for _ in range(6)] == ['escalated'] * 5 + ['completed']


def test_retries_of_one_request_count_once(alice, model, now, retries):
    model.script(*[error('network_error')] * 3, ANSWER)
    assert [send(alice, QUESTION)['status'] for _ in range(2)] == ['escalated', 'completed']


def test_short_time_left_does_not_count(model, now):
    model.script(*[error('timeout')] * 5, reply('hi'))
    for _ in range(5):
        with pytest.raises(llm.LLMError): llm.complete([{'role':'user','content':'x'}], timeout=2)
    assert llm.complete([{'role':'user','content':'x'}]).text == 'hi'


def test_log_names_the_error_only(alice, model, caplog):
    model.script(llm.LLMError(502, f'body {QUESTION}', 'http_500'))
    send(alice, QUESTION)
    assert 'model call failed: http_500' in caplog.text and QUESTION not in caplog.text


# --- document page

def test_document_page_holds_no_data(login, alice, anonymous):
    page = alice.get('/documents/1')
    assert page.status_code == 200 and page.text == anonymous.get('/documents/1').text == login('carol').get('/documents/999').text
    assert 'Remote' not in page.text
    assert login('carol').get('/api/documents/1/chunks').status_code == 404
