"""FastAPI application: startup, static files and routers."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import config, db
from src.api import ask, documents, session
from src.api import runs as runs_api
from src.controls import approval
from src.tracing import runs


@asynccontextmanager
async def lifespan(app):
    db.init_db()
    approval.recover_interrupted()
    runs.mark_interrupted()
    yield


app = FastAPI(title='NUSAskify', version='1.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=config.ROOT / 'static'), name='static')
app.include_router(session.router)
app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(runs_api.router)


@app.get('/', include_in_schema=False)
def index():
    return FileResponse(config.ROOT / 'static/index.html')


@app.get('/documents/{document_id}', include_in_schema=False)
def document_page(document_id: int):
    """An empty page. Its script loads the text from the API, which checks the session and the tenant."""
    return FileResponse(config.ROOT / 'static/document.html')
