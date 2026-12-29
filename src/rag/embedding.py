"""Local embedding model and vector similarity."""
import json
import math
import os
from functools import lru_cache

from fastapi import HTTPException

from src import config


@lru_cache(maxsize=1)
def embedding_model():
    os.environ.setdefault('HF_XET_CACHE', str(config.ROOT / '.cache' / 'xet'))
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(config.EMBED_MODEL, cache_folder=str(config.ROOT / '.cache' / 'models'))


def embed(texts):
    if not texts:
        return []
    try:
        vectors = embedding_model().encode(texts, show_progress_bar=False).tolist()
    except Exception as exc:
        raise HTTPException(503, 'Could not load or run the local embedding model; check dependencies and model download') from exc
    if len(vectors) != len(texts) or not vectors or any(not isinstance(v, list) or not v for v in vectors):
        raise HTTPException(502, 'Embedding model returned invalid vectors')
    size = len(vectors[0])
    if any(len(v) != size or any(not isinstance(n, (float, int)) or not math.isfinite(n) for n in v) for v in vectors):
        raise HTTPException(502, 'Embedding model returned inconsistent vectors')
    return vectors


def ensure_model(conn, vector):
    expected = json.dumps({'model': config.EMBED_MODEL, 'dimension': len(vector)}, sort_keys=True)
    row = conn.execute("SELECT value FROM settings WHERE key='embedding'").fetchone()
    if row and row['value'] != expected:
        raise HTTPException(409, 'Embedding model or dimension changed; use a fresh database and re-ingest documents')
    if not row:
        conn.execute("INSERT INTO settings(key,value) VALUES ('embedding',?)", (expected,))


def cosine(a, b):
    if len(a) != len(b):
        raise HTTPException(409, 'Embedding dimensions do not match; re-ingest documents')
    na = math.sqrt(sum(x*x for x in a)); nb = math.sqrt(sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b)) / (na*nb) if na and nb else 0.0
