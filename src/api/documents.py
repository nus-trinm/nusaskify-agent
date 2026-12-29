"""Upload, list, inspect and delete documents."""
import json
import sqlite3
from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from src import db
from src.controls.check_permission import check_document_write
from src.controls.identity import User, current_user
from src.rag import chunking, embedding, parsing

router = APIRouter()


@router.post('/api/documents', status_code=201)
async def upload(file: UploadFile = File(...), title: str = Form(...), version: str = Form(...),
                 valid_from: date = Form(...), valid_to: date = Form(...), user: User = Depends(current_user)):
    check_document_write(user)
    title, version = title.strip(), version.strip()
    if not title or not version or valid_to < valid_from:
        raise HTTPException(400, 'Title and version are required; valid_to must not precede valid_from')
    data = await file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, 'File exceeds 10 MB')
    text = parsing.parse_file(file.filename or '', data)
    semantic, structural = chunking.semantic_chunks(text), chunking.structure_chunks(text)
    all_chunks = semantic + structural
    vectors = embedding.embed(all_chunks)
    try:
        with db.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            embedding.ensure_model(conn, vectors[0])
            existing = conn.execute('SELECT id, valid_from, valid_to FROM documents WHERE tenant_id=? AND title=? AND status=\'active\'', (user.tenant_id,title)).fetchall()
            for doc in existing:
                # Historical versions may be uploaded in any order. Intersecting periods are rejected
                # unless the incoming version starts later, in which case the older period ends first.
                if doc['valid_from'] <= valid_to.isoformat() and doc['valid_to'] >= valid_from.isoformat():
                    if doc['valid_from'] >= valid_from.isoformat():
                        raise HTTPException(409, 'Overlapping version starts on or after this version; adjust validity dates')
                    end = (valid_from - timedelta(days=1)).isoformat()
                    conn.execute('UPDATE documents SET valid_to=? WHERE id=?', (end,doc['id']))
            cur = conn.execute('INSERT INTO documents(tenant_id,title,version,valid_from,valid_to,status,filename,created_at) VALUES(?,?,?,?,?,?,?,?)',
                             (user.tenant_id,title,version,valid_from.isoformat(),valid_to.isoformat(),'active',file.filename,db.utcnow()))
            doc_id = cur.lastrowid
            for strategy, chunks, offset in [('semantic',semantic,0), ('structure',structural,len(semantic))]:
                conn.executemany('INSERT INTO chunks(document_id,chunk_index,strategy,content,embedding) VALUES(?,?,?,?,?)',
                               [(doc_id,i,strategy,chunk,json.dumps(vectors[offset+i])) for i,chunk in enumerate(chunks)])
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, 'This tenant already has this title and version') from exc
    return {'id':doc_id, 'semantic_chunks':len(semantic), 'structure_chunks':len(structural)}


@router.get('/api/documents')
def list_documents(user: User = Depends(current_user)):
    with db.connect() as conn:
        return [dict(row) for row in conn.execute('SELECT * FROM documents WHERE tenant_id=? ORDER BY title, valid_from DESC', (user.tenant_id,))]


@router.get('/api/documents/{document_id}/chunks')
def get_chunks(document_id: int, user: User = Depends(current_user)):
    with db.connect() as conn:
        if not conn.execute('SELECT 1 FROM documents WHERE id=? AND tenant_id=?', (document_id,user.tenant_id)).fetchone():
            raise HTTPException(404, 'Document not found')
        return [dict(row) for row in conn.execute('SELECT id,document_id,chunk_index,strategy,content FROM chunks WHERE document_id=? ORDER BY strategy,chunk_index', (document_id,))]


@router.delete('/api/documents/{document_id}', status_code=204)
def delete_document(document_id: int, user: User = Depends(current_user)):
    check_document_write(user)
    with db.connect() as conn:
        if not conn.execute('DELETE FROM documents WHERE id=? AND tenant_id=?', (document_id,user.tenant_id)).rowcount:
            raise HTTPException(404, 'Document not found')
