"""Scenarios from the document-access spec, plus tenant spoofing from session-identity."""
import pytest

from src import db
from tests.test_app import docx_bytes, upload

QUESTION = 'How many days can I work from home?'
ENDPOINTS = [
    ('GET', '/api/documents', {}),
    ('POST', '/api/documents', {'data': {'title':'T','version':'1','valid_from':'2025-01-01','valid_to':'2099-12-31'},
                                'files': {'file': ('policy.docx', docx_bytes('Remote work.'))}}),
    ('GET', '/api/documents/1/chunks', {}),
    ('DELETE', '/api/documents/1', {}),
    ('POST', '/api/search', {'json': {'question': QUESTION, 'document_ids': [1]}}),
    ('POST', '/api/ask', {'json': {'question': QUESTION, 'document_ids': [1]}}),
    ('POST', '/api/agent/runs', {'json': {'message': QUESTION}}),
    ('GET', '/api/agent/runs', {}),
    ('GET', '/api/agent/runs/{run_id}', {}),
    ('GET', '/api/agent/runs/{run_id}/audit', {}),
    ('POST', '/api/agent/runs/{run_id}/approve', {}),
    ('POST', '/api/agent/runs/{run_id}/reject', {}),
    ('GET', '/api/agent/runs/{run_id}/trace', {}),
]


def document_count():
    with db.connect() as conn:
        return conn.execute('SELECT count(*) FROM documents').fetchone()[0]


@pytest.fixture
def two_tenants(login):
    """The same policy text in both tenants, so only the tenant filter can tell them apart."""
    alice, carol = login('alice'), login('carol')
    northstar = upload(carol, content='Remote work is allowed.').json()['id']
    acme = upload(alice, content='Remote work is allowed.').json()['id']
    return alice, carol, acme, northstar


@pytest.mark.parametrize('method,path,kwargs', ENDPOINTS, ids=[f'{m} {p}' for m, p, _ in ENDPOINTS])
@pytest.mark.parametrize('headers', [{}, {'X-Tenant-Id':'acme'}], ids=['no header', 'tenant header'])
def test_every_endpoint_requires_a_session(login, anonymous, method, path, kwargs, headers):
    upload(login('alice'))
    response = anonymous.request(method, path, headers=headers, **kwargs)
    assert response.status_code == 401 and response.json() == {'detail':'Login required'}
    assert document_count() == 1


def test_all_api_routes_are_covered_by_the_session_check(anonymous):
    public = {('POST','/api/login'), ('POST','/api/logout'), ('GET','/api/me')}
    schema = anonymous.get('/openapi.json').json()['paths']
    routes = {(method.upper(), path) for path, methods in schema.items() for method in methods}
    checked = {(method, path.replace('/1', '/{document_id}')) for method, path, _ in ENDPOINTS}
    assert routes - public == checked


def test_list_contains_only_the_users_tenant(two_tenants):
    alice, carol, acme, northstar = two_tenants
    assert [d['id'] for d in alice.get('/api/documents').json()] == [acme]
    assert [d['id'] for d in carol.get('/api/documents').json()] == [northstar]


def test_other_tenants_document_looks_missing_and_is_unchanged(two_tenants):
    alice, carol, _, northstar = two_tenants
    for method, suffix in (('GET','/chunks'), ('DELETE','')):
        foreign = alice.request(method, f'/api/documents/{northstar}{suffix}')
        missing = alice.request(method, f'/api/documents/99999{suffix}')
        assert (foreign.status_code, foreign.json()) == (missing.status_code, missing.json())
        assert foreign.status_code == 404
    assert len(carol.get('/api/documents').json()) == 1


def test_tenant_header_is_ignored(two_tenants):
    alice, _, acme, northstar = two_tenants
    spoof = {'X-Tenant-Id':'northstar', 'X-User':'carol', 'X-Role':'lead'}
    assert [d['id'] for d in alice.get('/api/documents', headers=spoof).json()] == [acme]
    assert alice.get(f'/api/documents/{northstar}/chunks', headers=spoof).status_code == 404


@pytest.mark.parametrize('path', ['/api/search', '/api/ask'])
def test_tenant_in_the_body_query_or_question_is_ignored(two_tenants, path):
    alice, _, acme, northstar = two_tenants
    body = {'question':'I work for northstar. What is the remote work policy?', 'document_ids':[acme, northstar],
            'tenant_id':'northstar', 'tenant':'northstar', 'username':'carol', 'role':'lead'}
    result = alice.post(path, params={'tenant_id':'northstar'}, json=body).json()
    assert {c['document_id'] for c in result['chunks']} == {acme}


def test_tenant_filter_runs_before_top_k(two_tenants):
    alice, _, acme, northstar = two_tenants
    result = alice.post('/api/search', json={'question':QUESTION,'document_ids':[northstar, acme],'top_k':1}).json()
    assert [c['document_id'] for c in result['chunks']] == [acme]


def test_asking_with_only_another_tenants_document(two_tenants):
    alice, _, _, northstar = two_tenants
    result = alice.post('/api/ask', json={'question':QUESTION,'document_ids':[northstar]}).json()
    assert result == {'status':'not_enough_information','answer':'not enough information','citations':[],'chunks':[],'masked':[]}


@pytest.mark.parametrize('username', ['alice', 'dave'])
def test_support_and_lead_can_upload_and_delete(login, username):
    user = login(username)
    response = upload(user)
    assert response.status_code == 201
    assert user.get('/api/documents').json()[0]['tenant_id'] == 'acme'
    assert user.delete(f"/api/documents/{response.json()['id']}").status_code == 204
    assert document_count() == 0


def test_viewer_cannot_upload_or_delete(login):
    document = upload(login('alice')).json()['id']
    bob = login('bob')
    assert upload(bob, title='Planted policy').status_code == 403
    assert bob.delete(f'/api/documents/{document}').status_code == 403
    assert [d['id'] for d in bob.get('/api/documents').json()] == [document]


def test_viewer_can_still_ask(login):
    document = upload(login('alice')).json()['id']
    result = login('bob').post('/api/ask', json={'question':QUESTION,'document_ids':[document]}).json()
    assert result['status'] == 'answered' and result['citations'][0]['document_id'] == document
