"""Load the sample documents into a running server, logged in as a user of each tenant."""
import json
import sys
from pathlib import Path

import httpx

# Demo users who may upload documents for each tenant.
UPLOADERS = {'acme': 'alice', 'northstar': 'carol'}

root = Path(__file__).resolve().parent.parent
url = sys.argv[1].rstrip('/') if len(sys.argv) > 1 else 'http://127.0.0.1:8000'
items = json.loads((root/'sample_docs/manifest.json').read_text())
for tenant, username in UPLOADERS.items():
    with httpx.Client(base_url=url, timeout=300) as client:
        client.post('/api/login', json={'username': username}).raise_for_status()
        for item in (i for i in items if i['tenant'] == tenant):
            path = root/'sample_docs'/item['file']
            with path.open('rb') as f:
                response = client.post('/api/documents', files={'file': (path.name, f)},
                                       data={k: item[k] for k in ('title', 'version', 'valid_from', 'valid_to')})
            print(tenant, path.name, response.status_code, response.text)
            response.raise_for_status()
        client.post('/api/logout')
