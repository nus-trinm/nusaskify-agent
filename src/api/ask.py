"""Search documents and answer questions with citations."""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src import config, db
from src.api import tenant
from src.rag import answer, retrieval

router = APIRouter()


class SearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_ids: list[int] = Field(min_length=1, max_length=100)
    top_k: int = Field(default=3, ge=1, le=20)
    strategy: str = Field(default='semantic', pattern='^(semantic|structure)$')


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_ids: list[int] = Field(min_length=1, max_length=100)


@router.post('/api/search')
def search(request: SearchRequest, tenant_id: str = Depends(tenant.tenant_header)):
    return {'chunks': retrieval.retrieve(tenant_id, request)}


@router.post('/api/ask')
def ask(request: AskRequest, tenant_id: str = Depends(tenant.tenant_header)):
    chunks = retrieval.retrieve(tenant_id, SearchRequest(question=request.question,document_ids=request.document_ids))
    # Gate on the best match, but pass the whole retrieved set: a relevant
    # supporting passage may rank below a less relevant high-scoring chunk.
    has_match = bool(chunks and chunks[0]['score'] >= config.RETRIEVAL_MIN_SCORE)
    text, ids = answer.generate(request.question, chunks) if has_match else ('not enough information', [])
    status = 'answered' if ids else 'not_enough_information'
    citations = [c for c in chunks if c['id'] in ids]
    with db.connect() as conn:
        conn.execute('INSERT INTO query_logs(tenant_id,question,document_ids,retrieved_chunk_ids,status,answer,created_at) VALUES(?,?,?,?,?,?,?)',
                   (tenant_id,request.question,json.dumps(request.document_ids),json.dumps([c['id'] for c in chunks]),status,text,db.utcnow()))
    return {'status':status,'answer':text,'citations':citations,'chunks':chunks}
