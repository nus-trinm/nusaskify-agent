"""Load a folder of documents into a running server, logged in as a user of each tenant.

Usage: seed.py [url] [folder]   (default folder: sample_docs)
"""
import json
import sys
from pathlib import Path

import httpx

# Demo users who may upload documents for each tenant.
UPLOADERS = {'acme': 'alice', 'northstar': 'carol'}
ROOT = Path(__file__).resolve().parent.parent


def load(login, folder, show=lambda *values: None):
    """Upload every document of the folder. `login` returns a client for a username."""
    items = json.loads((folder / 'manifest.json').read_text())
    for tenant, username in UPLOADERS.items():
        client = login(username)
        for item in (i for i in items if i['tenant'] == tenant):
            path = folder / item['file']
            response = client.post('/api/documents', files={'file': (path.name, path.read_bytes())},
                                   data={k: item[k] for k in ('title', 'version', 'valid_from', 'valid_to')})
            show(tenant, path.name, response.status_code, response.text)
            response.raise_for_status()
        client.post('/api/logout')


def login_to(url, timeout=300, **options):
    """Return a login function for a running server."""
    def login(username):
        client = httpx.Client(base_url=url, timeout=timeout, **options)
        client.post('/api/login', json={'username': username}).raise_for_status()
        return client
    return login


if __name__ == '__main__':
    load(login_to(sys.argv[1].rstrip('/') if len(sys.argv) > 1 else 'http://127.0.0.1:8000'),
         ROOT / (sys.argv[2] if len(sys.argv) > 2 else 'sample_docs'), print)
