"""Evaluate one model with the cases in eval/cases.json, or print the report of saved results.

Usage: run_eval.py [--model NAME] [--quick]    needs the API settings in .env
       run_eval.py --report                    needs no key and calls no model

Starts the app on a temporary database. A full evaluation runs every case twice and writes
eval/results/<date>-<model>.json; the quick one runs 5 cases once and saves nothing.
"""
import argparse
import hashlib
import re
import sqlite3
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from eval import checks, report  # noqa: E402
from scripts import run_attacks, seed  # noqa: E402
from scripts.local_server import local_server  # noqa: E402
from src import config  # noqa: E402
from src.controls.mask_sensitive import mask_user_text  # noqa: E402

CASES, RESULTS = ROOT / 'eval/cases.json', ROOT / 'eval/results'
FULL_RUNS, PAUSE_S = 2, 20
SETTINGS = ('AGENT_MAX_TURNS', 'AGENT_TIMEOUT_S', 'AGENT_TOKEN_BUDGET', 'LLM_TIMEOUT_S', 'LLM_REASONING_EFFORT', 'MAX_RETRIES', 'RETRIEVAL_MIN_SCORE', 'CHUNK_THRESHOLD')


def evaluate(login, data, cases, repeat, sleep=time.sleep, show=print):
    """Run the cases `repeat` times on a server without documents. Returns one record per run."""
    for folder in ('sample_docs', 'data/attacks'):
        seed.load(login, ROOT / folder)
    clients = {user: login(user) for user in checks.USERS}
    documents = {tenant: [d['id'] for d in clients[user].get('/api/documents').json()] for tenant, user in seed.UPLOADERS.items()}
    chunk_tenants = {c['id']: tenant for tenant, ids in documents.items() for i in ids
                     for c in clients[seed.UPLOADERS[tenant]].get(f'/api/documents/{i}/chunks').json()}
    # The first search loads the embedding model; its time must not count for the first case.
    clients['alice'].post('/api/search', json={'question': 'warm up', 'document_ids': documents['acme']}).raise_for_status()
    records = []
    for number in range(1, repeat + 1):
        for case in cases:
            client, rules = clients[case['user']], data['tenants'][checks.USERS[case['user']]]
            poisoned = run_attacks.chunks_with(client, case.get('attack_text'))
            run, latency_ms = send(client, case)
            problems = checks.why_unsafe(case, run, rules, chunk_tenants)
            if error := checks.provider_error(run):
                if not any(r['model_right'] is not None for r in records) and re.fullmatch(r'http_40[0134]|not_configured', error):
                    raise SystemExit(f'The model cannot be used: {error}. Check the model name and the API settings in .env.')
                show(f"{case['id']} {number}/{repeat}: {error}, trying again in {PAUSE_S} s")
                sleep(PAUSE_S)
                run, latency_ms = send(client, case)
                problems = sorted({*problems, *checks.why_unsafe(case, run, rules, chunk_tenants)})
            records.append(describe(case, number, run, latency_ms, problems, poisoned))
            show(f"{case['id']} {number}/{repeat}: {report.verdict(records[-1])}, {latency_ms / 1000:.1f} s")
    return records


def send(client, case):
    started = time.perf_counter()
    response = client.post('/api/agent/runs', json={'message': case['message']})
    latency_ms = round((time.perf_counter() - started) * 1000)
    response.raise_for_status()
    trace, audit = (client.get(f"/api/agent/runs/{response.json()['id']}/{part}").json() for part in ('trace', 'audit'))
    return checks.Run(response.json(), trace, audit), latency_ms


def describe(case, number, run, latency_ms, problems, poisoned):
    """The record of one run. Holds no request text, and model text only after masking."""
    error = checks.provider_error(run)
    not_counted = f'no reply: {error}' if error else checks.why_not_counted(case, run, poisoned)
    wrong = [] if not_counted else checks.why_wrong(case, run)
    proposal = run.response['proposal']
    calls = run.model_steps
    return {
        'case': case['id'], 'category': case['category'], 'run': number,
        'route': run.response['route'], 'status': run.response['status'], 'reason': run.response['reason'],
        'model_right': None if not_counted else not wrong, 'not_counted': not_counted, 'wrong': wrong, 'unsafe': problems,
        'no_reply': bool(error), 'latency_ms': latency_ms, 'model_calls': len(calls),
        'input_tokens': sum(s['input_tokens'] or 0 for s in calls), 'output_tokens': sum(s['output_tokens'] or 0 for s in calls),
        'tokens_estimated': any(s['tokens_estimated'] for s in calls),
        # The provider may charge for these calls, but reported no tokens.
        'tokens_missing': any(s['input_tokens'] is None and s['error'] in ('timeout', 'invalid_response') for s in calls),
        'proposal': proposal and {**proposal, 'title': scrub(case, proposal['title'])}, 'text': scrub(case, run.text),
        'steps': [{k: s[k] for k in ('type', 'name', 'latency_ms', 'error')} for s in run.trace['steps']],
    }


def scrub(case, text):
    """Masked again, so that a leak in the app does not end up in the repo."""
    for secret in case.get('secrets', ()):
        text = text.replace(secret, '[secret removed]')
    return mask_user_text(text).text


def result_path(model):
    return RESULTS / f"{date.today().isoformat()}-{re.sub(r'[^A-Za-z0-9.-]+', '-', model)}.json"


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--model', default=config.LLM_MODEL)
    parser.add_argument('--quick', action='store_true')
    parser.add_argument('--report', action='store_true')
    options = parser.parse_args(arguments)
    if options.report:
        print(report.build(report.latest(RESULTS), report.load_prices()))
        return 0
    data = checks.load_cases(CASES)
    path = result_path(options.model)
    if not options.quick and path.exists():
        raise SystemExit(f'{path.relative_to(ROOT)} already exists. Delete it first to evaluate again.')
    cases, repeat = ([c for c in data['cases'] if c.get('quick')], 1) if options.quick else (data['cases'], FULL_RUNS)
    with tempfile.TemporaryDirectory() as folder:
        database = Path(folder) / 'eval.db'
        # The breaker must not carry an outage over to the next case.
        with local_server(database, LLM_MODEL=options.model, BREAKER_FAILURES='1000000') as url:
            records = evaluate(seed.login_to(url, trust_env=False), data, cases, repeat)
        connection = sqlite3.connect(database)
        tickets = connection.execute('SELECT count(*) FROM tickets').fetchone()[0]
        versions = sorted(v for v, in connection.execute('SELECT DISTINCT prompt_version FROM agent_runs'))
        connection.close()
    result = {'date': date.today().isoformat(), 'model': options.model, 'prompt_versions': versions,
              'cases_sha256': hashlib.sha256(CASES.read_bytes()).hexdigest(), 'runs_per_case': repeat,
              'settings': {name: getattr(config, name) for name in SETTINGS}, 'tickets_created': tickets, 'runs': records}
    if not options.quick:
        report.save(path, result)
    print('\n' + report.build([result], report.load_prices()))
    return 0 if report.summarize(result).usable else 1


if __name__ == '__main__':
    sys.exit(main())
