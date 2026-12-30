"""Run the app in its own process, on a free port and with its own settings."""
import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
NORMAL_USE = {'AGENT_ENABLED': 'true', 'TICKET_CREATION_ENABLED': 'true', 'FAKE_MODEL_TIMEOUT': '0', 'TICKET_SYSTEM_DOWN': '0'}


@contextmanager
def local_server(database, output=None, log_level='warning', start_timeout=60, **settings):
    """Yield the URL. The process is killed at the end, as a crash would. `output` receives its log."""
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'src.main:app', '--host', '127.0.0.1', '--port', str(port), '--log-level', log_level],
                               cwd=ROOT, env={**os.environ, **NORMAL_USE, 'DATABASE_PATH': str(database), **settings}, stdout=output, stderr=output)
    try:
        url, deadline = f'http://127.0.0.1:{port}', time.monotonic() + start_timeout
        while True:
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError('the server did not start')
            try:
                httpx.get(url, trust_env=False)
                break
            except httpx.TransportError:
                time.sleep(0.05)
        yield url
    finally:
        process.kill()
        process.wait()
