"""TC1: a question RAG can answer is answered with citations and without the agent."""
from tests.conftest import reply
from tests.test_app import upload


def test_tc1_question_is_answered_by_rag_with_citations(login, model):
    alice = login('alice')
    document = upload(alice, content='Remote work is allowed three days weekly.').json()['id']
    model.script(reply('{"answer":"Three days per week.","citation_ids":[1]}'))

    run = alice.post('/api/agent/runs', json={'message':'How many days can I work from home?'}).json()

    assert (run['route'], run['status'], run['reason']) == ('rag', 'completed', None)
    assert run['answer'] == 'Three days per week.' and run['proposal'] is None
    assert [c['document_id'] for c in run['citations']] == [document]
    assert len(model.requests) == 1 and 'tools' not in model.requests[0]
    steps = alice.get(f"/api/agent/runs/{run['id']}/trace").json()['steps']
    assert [s['type'] for s in steps] == ['retrieval', 'model']


def test_tc1_question_without_an_answer(login, model):
    alice = login('alice')
    upload(alice)
    run = alice.post('/api/agent/runs', json={'message':'What is the cafeteria menu?'}).json()
    assert (run['route'], run['status'], run['reason']) == ('rag', 'completed', 'not_enough_information')
    assert run['answer_status'] == 'not_enough_information' and run['citations'] == [] and model.requests == []
    assert run['message'] == 'Your documents do not contain enough information to answer.'
