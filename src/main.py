"""FastAPI application: startup, static files and routers."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src import config, db
from src.api import ask, documents, session


@asynccontextmanager
async def lifespan(app):
    db.init_db()
    yield


app = FastAPI(title='NUSAskify', version='1.0', lifespan=lifespan)
app.mount('/static', StaticFiles(directory=config.ROOT / 'static'), name='static')
app.include_router(session.router)
app.include_router(documents.router)
app.include_router(ask.router)


@app.get('/', include_in_schema=False)
def index():
    return FileResponse(config.ROOT / 'static/index.html')
