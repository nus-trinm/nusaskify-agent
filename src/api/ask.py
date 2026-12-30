"""Search documents and answer questions with citations."""
import json

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src import db
from src.controls.identity import User, current_user
from src.controls.mask_sensitive import mask_known_formats, mask_user_text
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
    question = mask_user_text(request.question)
    query = retrieval.SearchQuery(question.text, request.document_ids, request.top_k, request.strategy)
    chunks = retrieval.retrieve(user.tenant_id, query)
    # The passage IDs are enough for the alert in ops/alerts.sql.
    _log(user, '', request.document_ids, chunks, 'search', '')
    return {'chunks': chunks, 'masked': list(question.found)}


@router.post('/api/ask')
def ask(request: AskRequest, user: User = Depends(current_user)):
    question = mask_user_text(request.question)
    result = answer.answer_question(user.tenant_id, question.text, request.document_ids)
    _log(user, question.text, request.document_ids, result['chunks'], result['status'], mask_known_formats(result['answer']).text)
    return {**result, 'masked': list(question.found)}


def _log(user, question, document_ids, chunks, status, answer_text):
    with db.connect() as conn:
        conn.execute('INSERT INTO query_logs(tenant_id,question,document_ids,retrieved_chunk_ids,status,answer,created_at) VALUES(?,?,?,?,?,?,?)',
                     (user.tenant_id, question, json.dumps(document_ids), json.dumps([c['id'] for c in chunks]), status, answer_text, db.utcnow()))
