"""Tenant-scoped similarity search over stored chunks."""
import json
from datetime import date

from fastapi import HTTPException

from src import db
from src.rag import embedding


def retrieve(tenant_id, request):
    if not request.question.strip():
        raise HTTPException(422, 'Question must not be blank')
    vector = embedding.embed([request.question])[0]
    today = date.today().isoformat()
    placeholders = ','.join('?' for _ in request.document_ids)
    with db.connect() as conn:
        embedding.ensure_model(conn, vector)
        # SQL scopes eligible rows before any similarity calculation or top-k selection.
        rows = conn.execute(f'''SELECT c.id, c.document_id, c.chunk_index, c.content, c.embedding,
                d.title, d.version FROM chunks c JOIN documents d ON d.id=c.document_id
                WHERE d.tenant_id=? AND d.id IN ({placeholders}) AND d.status='active'
                AND d.valid_from<=? AND d.valid_to>=? AND c.strategy=?''',
                (tenant_id,*request.document_ids,today,today,request.strategy)).fetchall()
    results = []
    for row in rows:
        item = dict(row); chunk_vector = json.loads(item.pop('embedding'))
        item['score'] = round(embedding.cosine(vector,chunk_vector), 6)
        results.append(item)
    return sorted(results, key=lambda x: (-x['score'],x['id']))[:request.top_k]
