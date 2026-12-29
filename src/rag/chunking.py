"""Split document text into semantic and structure-based chunks."""
import re

from src import config
from src.rag import embedding


def pieces(text):
    return [p.strip() for p in re.split(r'\n\s*\n|(?<=[.!?])\s+', text) if p.strip()]


def bounded_parts(items):
    out = []
    for item in items:
        while len(item) > config.MAX_CHARS:
            cut = item.rfind(' ', 0, config.MAX_CHARS + 1)
            cut = cut if cut > 0 else config.MAX_CHARS
            out.append(item[:cut].strip()); item = item[cut:].strip()
        if item:
            out.append(item)
    return out


def semantic_chunks(text):
    parts = bounded_parts(pieces(text))
    if not parts:
        return []
    vectors = embedding.embed(parts)
    chunks, current = [], parts[0]
    for i in range(1, len(parts)):
        if embedding.cosine(vectors[i-1], vectors[i]) < config.CHUNK_THRESHOLD or len(current) + len(parts[i]) + 1 > config.MAX_CHARS:
            chunks.append(current); current = parts[i]
        else:
            current += ' ' + parts[i]
    chunks.append(current)
    return chunks


def structure_chunks(text):
    return bounded_parts([p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()])
