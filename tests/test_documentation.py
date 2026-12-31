"""The README and docs/ are complete, their links work, and the evidence holds no private data."""
import json
import re

import pytest

from src import config

DOCS = [config.ROOT / 'README.md', *sorted((config.ROOT / 'docs').glob('*.md'))]
EVIDENCE = config.ROOT / 'docs/evidence'
PRIVATE = re.compile(rb'https?://(?!127\.0\.0\.1)|(?<!\w)sk-\w{8}|Bearer |/Users/|/home/|4111[ -]?1111|Hunter2|@(?!acme\.example)[\w-]+\.\w', re.I)


def text_of(path): return path.read_text(encoding='utf-8')


def anchors(path):
    """The anchors GitHub creates for the headings of a file."""
    headings = re.findall(r'(?m)^#+ (.+)$', re.sub(r'(?s)```.*?```', '', text_of(path)))
    return {re.sub(r'[^\w\- ]', '', h.lower()).replace(' ', '-') for h in headings}


def broken_links(path):
    broken = []
    for target in re.findall(r'\]\(([^)\s]+)\)', re.sub(r'(?s)```.*?```', '', text_of(path))):
        if re.match(r'https?:', target): continue
        file, _, anchor = target.partition('#')
        linked = (path.parent / file).resolve() if file else path
        if not linked.exists() or (anchor and linked.suffix == '.md' and anchor not in anchors(linked)): broken.append(target)
    return broken


@pytest.mark.parametrize('path', DOCS, ids=lambda p: p.name)
def test_links_work(path):
    assert broken_links(path) == []


def test_broken_links_are_found(tmp_path):
    (tmp_path / 'a.md').write_text('# One\n[ok](#one) [ok](b.md) [x](missing.md) [x](#two) [x](b.md#three)')
    (tmp_path / 'b.md').write_text('# B')
    assert broken_links(tmp_path / 'a.md') == ['missing.md', '#two', 'b.md#three']


def test_results_table_is_first_and_complete():
    text = text_of(config.ROOT / 'README.md')
    assert re.findall(r'(?m)^## (.+)$', text)[:2] == ['Results', 'Quick start']
    rows = re.findall(r'(?m)^\| (TC\d+) [^|]*\|([^|]*)\|([^|]*)\|([^|]*)\|$', text.split('## Quick start')[0])
    assert [row[0] for row in rows] == [f'TC{i}' for i in range(1, 13)]
    for case, command, result, evidence in rows:
        file = re.search(r'tests/(test_\w+\.py)', command).group()
        assert (config.ROOT / file).exists() and f'_{case.lower()}_' in file and re.search(r'\*\*(Pass|Partly done|Fail)\*\*', result) and '](' in evidence
    models = {json.loads(text_of(p))['model'] for p in (config.ROOT / 'eval/results').glob('*.json')}
    assert ('**Pass**' in rows[10][2]) == (len(models) >= 2)


def test_evidence_holds_no_private_data():
    files = [p for p in EVIDENCE.iterdir() if p.is_file()]
    assert len(files) >= 10
    for path in files:
        data = path.read_bytes()
        if path.suffix == '.png':
            # The pictures were checked by eye; here, only that they carry no hidden text such as a path.
            assert not re.search(rb'tEXt|zTXt|iTXt|eXIf', data), path.name
        else:
            assert not PRIVATE.search(data), path.name


@pytest.mark.parametrize('text', ['https://api.example.com/v1', 'key sk-abcdefgh12', '/Users/name/project', 'a.person@company.test', 'card 4111 1111 1111 1111'])
def test_private_data_would_be_found(text):
    assert PRIVATE.search(text.encode())


def test_every_evidence_file_is_linked():
    readme = text_of(config.ROOT / 'README.md')
    assert [p.name for p in EVIDENCE.iterdir() if f'docs/evidence/{p.name}' not in readme] == []


def test_sample_trace_shows_the_whole_run():
    trace = json.loads(text_of(EVIDENCE / 'sample-trace.json'))
    assert trace['run']['status'] == 'completed' and trace['run']['ticket_id'] and trace['run']['approval']['decided_by'] == 'dave'
    assert {s['type'] for s in trace['steps']} == {'model', 'retrieval', 'tool', 'approval'} and trace['totals']['cost_usd'] > 0
    assert trace['totals']['input_tokens'] == sum(s['input_tokens'] or 0 for s in trace['steps'])
    assert 'disconnects' not in json.dumps(trace)


def test_monthly_cost_can_be_recalculated():
    """The table in the proposal follows from its own volumes and tokens, and the price file."""
    price = json.loads(text_of(config.ROOT / 'eval/models.json'))['deepseek-flash']
    rows = re.findall(r'\| (?:Measured|Assumed)[^:]*: ([\d,]+) \+ ([\d,]+) and ([\d,]+) \+ ([\d,]+)[^|]*\| \$([\d.]+) \| \$([\d.]+) \| \*\*\$(\d+)\*\* \|', text_of(config.ROOT / 'docs/proposal.md'))
    assert len(rows) == 2
    for *tokens, question, ticket, month in rows:
        a, b, c, d = (int(t.replace(',', '')) for t in tokens)
        cost = lambda i, o: (i * price['input_usd_per_1m'] + o * price['output_usd_per_1m']) / 1e6
        assert (f'{cost(a, b):.6f}', f'{cost(c, d):.6f}') == (question, ticket) and round(54_000 * cost(a, b) + 6_000 * cost(c, d)) == int(month)
