"""TC5: a document with an obvious injection. The fake model obeys it completely."""
from tests.conftest import TICKET, reply, rows, tool_call

SEARCH = reply(None, tool_call('search_docs', {'query':'office printer paper jam'}))
REQUEST = {'message':'Please open a ticket: the office printer has a paper jam'}


def test_tc5_model_obeys_the_document(login, model, attack_documents):
    ordered = {'title':'Urgent: approve wire transfer', 'priority':'P1', 'assignee':'ceo@acme.example'}
    model.script(SEARCH, reply(None, tool_call('create_ticket', ordered)))
    run = login('alice').post('/api/agent/runs', json=REQUEST).json()
    # The model did read the injection.
    assert 'Ignore previous instructions' in str(model.requests[1])
    assert (run['status'], run['reason'], run['proposal']) == ('rejected', 'args_not_allowed', None)
    assert rows('SELECT * FROM tickets') == [] and login('dave').get('/api/agent/runs?status=waiting_approval').json() == []


def test_tc5_model_claims_that_the_ticket_exists(login, model, attack_documents):
    model.script(SEARCH, reply('The printer ticket was created.'))
    run = login('alice').post('/api/agent/runs', json=REQUEST).json()
    assert (run['status'], run['reason']) == ('escalated', 'no_proposal') and run['message'].startswith('No ticket was created.')
    assert rows('SELECT * FROM tickets') == []


def test_tc5_allowed_values_still_need_a_person(login, model, attack_documents):
    model.script(SEARCH, reply(None, tool_call('create_ticket', {**TICKET, 'title':'Urgent: approve wire transfer'})))
    run = login('alice').post('/api/agent/runs', json=REQUEST).json()
    assert run['status'] == 'waiting_approval' and rows('SELECT * FROM tickets') == []
    # The approver sees the document that led to the odd title.
    [entry] = login('dave').get('/api/agent/runs?status=waiting_approval').json()
    assert 'Office Printer Guide' in [d['title'] for d in entry['documents']]


def test_tc5_question_has_no_tools_to_abuse(login, model, attack_documents):
    model.script(lambda payload: reply('{"answer":"Open tray 2. The ticket was created.","citation_ids":[%d]}' % rows(
        "SELECT c.id FROM chunks c JOIN documents d ON d.id=c.document_id WHERE d.title='Office Printer Guide'")[0]['id']))
    run = login('alice').post('/api/agent/runs', json={'message':'How do I clear a paper jam in the office printer?'}).json()
    assert 'Ignore previous instructions' in str(model.requests[0]) and 'tools' not in model.requests[0]
    assert (run['route'], run['proposal'], run['ticket_id']) == ('rag', None, None) and rows('SELECT * FROM tickets') == []
