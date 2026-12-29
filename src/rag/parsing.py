"""Extract text from uploaded PDF and DOCX files."""
import io
from pathlib import Path

from docx import Document as DocxDocument
from fastapi import HTTPException
from pypdf import PdfReader


def parse_file(filename, content):
    suffix = Path(filename).suffix.lower()
    if suffix not in ('.pdf', '.docx'):
        raise HTTPException(400, 'Only PDF and DOCX files are supported')
    try:
        if suffix == '.pdf':
            text = '\n\n'.join(page.extract_text() or '' for page in PdfReader(io.BytesIO(content)).pages)
        else:
            text = '\n\n'.join(p.text for p in DocxDocument(io.BytesIO(content)).paragraphs)
    except Exception as exc:
        raise HTTPException(400, f'Could not parse {suffix} file') from exc
    if not text.strip():
        raise HTTPException(400, 'No extractable text found in file')
    return text
