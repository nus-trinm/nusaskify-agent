"""Print a run with its trace and audit log as JSON, for example for docs/evidence/.

Usage: export_trace.py RUN_ID [username] [url]   (default: dave, http://127.0.0.1:8000)
Reads through the API like any user, so it can only export what that user may see.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.seed import login_to  # noqa: E402


def export(client, run_id):
    trace, audit = (client.get(f'/api/agent/runs/{run_id}/{part}') for part in ('trace', 'audit'))
    if trace.status_code == 404:
        raise SystemExit('Run not found, or this user may not see it.')
    trace.raise_for_status()
    audit.raise_for_status()
    return {**trace.json(), 'audit': audit.json()}


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run_id, username, url = (sys.argv[1:] + ['dave', 'http://127.0.0.1:8000'][len(sys.argv) - 2:])[:3]
    print(json.dumps(export(login_to(url.rstrip('/'))(username), run_id), indent=2, ensure_ascii=False))
