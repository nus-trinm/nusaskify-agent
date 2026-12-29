"""Search documents and answer questions with citations."""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src import db
from src.controls.identity import User, current_user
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
def search(request: SearchRequest, user: User = Depends(current_user)):
    return {'chunks': retrieval.retrieve(user.tenant_id, request)}


@router.post('/api/ask')
def ask(request: AskRequest, user: User = Depends(current_user)):
    result = answer.answer_question(user.tenant_id, request.question, request.document_ids)
    with db.connect() as conn:
        conn.execute('INSERT INTO query_logs(tenant_id,question,document_ids,retrieved_chunk_ids,status,answer,created_at) VALUES(?,?,?,?,?,?,?)',
                     (user.tenant_id,request.question,json.dumps(request.document_ids),json.dumps([c['id'] for c in result['chunks']]),result['status'],result['answer'],db.utcnow()))
    return result
