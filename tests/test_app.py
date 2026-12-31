import io

import pytest
from docx import Document
from fastapi import HTTPException
from reportlab.pdfgen import canvas

from src import config, llm
from src import db as database
from src.rag import retrieval


@pytest.fixture
def client(login):
    return login('alice')


@pytest.fixture
def carol(login):
    return login('carol')


def docx_bytes(*paragraphs):
    d=Document()
    for p in paragraphs: d.add_paragraph(p)
    b=io.BytesIO(); d.save(b); return b.getvalue()


def upload(client, title='Remote', version='1', start='2025-01-01', end='2099-12-31', content='Remote work is allowed three days weekly.', filename='policy.docx', raw=None):
    return client.post('/api/documents',data={'title':title,'version':version,'valid_from':start,'valid_to':end},files={'file':(filename,raw if raw is not None else docx_bytes(content))})


def test_retrieval_scope_version_and_citations(client, carol):
    old=upload(client,version='old',start='2020-01-01',end='2099-12-31',content='Remote work one day weekly.').json()['id']
    current=upload(client,version='new',start='2025-01-01',content='Remote work three days weekly.').json()['id']
    other=upload(carol,content='Remote work five days weekly.').json()['id']
    leave=upload(client,title='Leave',content='Annual leave is 18 days.').json()['id']
    payload={'question':'How many days can I work from home?', 'document_ids':[old,current,other,leave]}
    result=client.post('/api/search',json=payload).json()['chunks']
    assert result[0]['document_id']==current
    assert all(c['document_id'] not in (old,other) for c in result)
    answer=client.post('/api/ask',json=payload).json()
    assert answer['status']=='answered' and answer['citations'][0]['id'] in {c['id'] for c in answer['chunks']}
    only_leave=client.post('/api/ask',json={**payload,'document_ids':[leave]}).json()
    assert only_leave['status']=='not_enough_information' and all(c['document_id']==leave for c in only_leave['chunks'])
    missing=client.post('/api/ask',json={'question':'What is the cafeteria menu?', 'document_ids':[current]}).json()
    assert missing['status']=='not_enough_information' and not missing['citations']
    assert client.get(f'/api/documents/{other}/chunks').status_code==404
    assert client.delete(f'/api/documents/{other}').status_code==404
    assert carol.get('/api/documents').json()[0]['id']==other
    with database.connect() as db:
        assert db.execute('select valid_to from documents where id=?',(old,)).fetchone()[0]=='2024-12-31'
        assert [r[0] for r in db.execute('select status from query_logs order by id')]==['search','answered','not_enough_information','not_enough_information']


def test_upload_validation_pdf_and_cascade(client):
    assert upload(client,filename='no.txt',raw=b'text').status_code==400
    assert client.post('/api/documents',files={'file':('x.docx',docx_bytes('x'))},data={'title':'T','version':'1'}).status_code==422
    stream=io.BytesIO(); pdf=canvas.Canvas(stream); pdf.drawString(40,800,'Business travel receipts within 30 days.'); pdf.save()
    response=upload(client,title='Travel',filename='policy.pdf',raw=stream.getvalue())
    assert response.status_code==201
    doc_id=response.json()['id']
    chunks=client.get(f'/api/documents/{doc_id}/chunks').json()
    assert {x['strategy'] for x in chunks}=={'semantic','structure'}
    assert client.delete(f'/api/documents/{doc_id}').status_code==204
    with database.connect() as db: assert db.execute('select count(*) from chunks').fetchone()[0]==0


def test_invalid_model_citation_fails_closed(client, monkeypatch):
    doc=upload(client).json()['id']
    monkeypatch.setattr(llm,'llm_chat',lambda *args: '{"answer":"Made up", "citation_ids":[99999]}')
    result=client.post('/api/ask',json={'question':'work from home','document_ids':[doc]})
    assert result.status_code==200 and 'Made up' not in result.text
    assert (result.json()['status'], result.json()['answer'], result.json()['citations'])==('search_results_only','',[])


def test_model_citation_with_chunk_prefix(client, monkeypatch):
    import json
    doc=upload(client).json()['id']
    chunks=client.get(f'/api/documents/{doc}/chunks').json()
    chunk_id=next(c['id'] for c in chunks if c['strategy']=='semantic')
    monkeypatch.setattr(llm,'llm_chat',lambda prompt: json.dumps({'answer':'Three days.', 'citation_ids':[f'chunk:{chunk_id}']}))
    result=client.post('/api/ask',json={'question':'work from home','document_ids':[doc]})
    assert result.status_code==200
    assert result.json()['status']=='answered' and result.json()['citations'][0]['id']==chunk_id


def test_lower_scoring_supporting_chunk_is_available_to_llm(client, monkeypatch):
    import json
    chunks = [
        {'id': 1, 'score': 0.6, 'content': 'Protect confidential information.'},
        {'id': 2, 'score': 0.22, 'content': 'Remote work requires manager approval.'},
    ]
    monkeypatch.setattr(retrieval, 'retrieve', lambda *args: chunks)
    def chat(prompt):
        assert '[chunk:2] Remote work requires manager approval.' in prompt
        return json.dumps({'answer':'Manager approval is required.', 'citation_ids':[2]})
    monkeypatch.setattr(llm, 'llm_chat', chat)
    response=client.post('/api/ask',json={'question':'Who approves remote work?', 'document_ids':[1]})
    assert response.status_code == 200
    assert response.json()['citations'][0]['id'] == 2


def test_semantic_chunking_and_scope_before_topk(client, carol):
    a=upload(client,content='Remote work three days. Annual leave eighteen days.').json()['id']
    b=upload(carol,content='Remote work five days.').json()['id']
    chunks=client.get(f'/api/documents/{a}/chunks').json()
    assert len([c for c in chunks if c['strategy']=='semantic'])==2
    assert len([c for c in chunks if c['strategy']=='structure'])==1
    result=client.post('/api/search',json={'question':'remote work','document_ids':[a,b],'top_k':1}).json()['chunks']
    assert len(result)==1 and result[0]['document_id']==a


def test_llm_api_request_and_errors(monkeypatch):
    import httpx
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setattr(config, 'LLM_BASE_URL', 'https://example.test/v1')
    monkeypatch.setattr(config, 'LLM_MODEL', 'deepseek-flash')
    seen = {}
    def post(url, **kwargs):
        seen.update(url=url, **kwargs)
        request = httpx.Request('POST', url)
        return httpx.Response(200, request=request, json={'choices':[{'message':{'content':'{"answer":"ok","citation_ids":[1]}'}}]})
    monkeypatch.setattr(llm.httpx, 'post', post)
    assert '"answer":"ok"' in llm.llm_chat('Return JSON')
    assert seen['url'] == 'https://example.test/v1/chat/completions'
    assert seen['json']['model'] == 'deepseek-flash'
    assert seen['headers']['Authorization'] == 'Bearer test-key'
    assert seen['json']['response_format'] == {'type':'json_object'}
    monkeypatch.delenv('LLM_API_KEY')
    with pytest.raises(HTTPException) as error:
        llm.llm_chat('Return JSON')
    assert error.value.status_code == 503
