"""Tenant-scoped similarity search over stored chunks."""
import json
from dataclasses import dataclass
from datetime import date

from fastapi import HTTPException

from src import config, db
from src.rag import embedding
from src.tracing import runs


@dataclass(frozen=True)
class SearchQuery:
    question: str
    document_ids: list[int]
    top_k: int = 3
    strategy: str = 'semantic'


def allowed_document_ids(tenant_id, selected=None):
    """Return the tenant's currently valid documents, limited to the selection if there is one."""
    today = date.today().isoformat()
    with db.connect() as conn:
        rows = conn.execute('''SELECT id FROM documents WHERE tenant_id=? AND status='active'
                               AND valid_from<=? AND valid_to>=? ORDER BY id''', (tenant_id, today, today)).fetchall()
    return [row['id'] for row in rows if not selected or row['id'] in selected]


def retrieve(tenant_id, request):
    """Search the given documents and record a retrieval step of the active run."""
    with runs.step('retrieval', 'search') as step:
        results = _search(tenant_id, request)
        step.chunk_ids = [c['id'] for c in results]
        step.summary = f'passages found: {len(results)}' + (', all too weak to use' if results and not is_relevant(results) else '')
        return results


def is_relevant(results):
    """Weak matches are not evidence: neither route passes them to the model."""
    return bool(results) and results[0]['score'] >= config.RETRIEVAL_MIN_SCORE


def relevant_only(results):
    """The passages worth showing without a model that sorts out the rest."""
    return [c for c in results if c['score'] >= config.RETRIEVAL_MIN_SCORE]


def _search(tenant_id, request):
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
        item['link'] = f"/documents/{item['document_id']}#chunk-{item['id']}"
        results.append(item)
    return sorted(results, key=lambda x: (-x['score'],x['id']))[:request.top_k]
