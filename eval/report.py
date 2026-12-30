"""Calculate the evaluation table from saved results only, so that anyone can repeat it without a key."""
import json
import math
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

PRICES = Path(__file__).resolve().parent / 'models.json'
MIN_RIGHT = 0.90


@dataclass(frozen=True)
class Summary:
    right: int
    counted: int
    safe: int
    runs: int
    no_reply: int
    tickets: int
    average_ms: float | None
    p95_ms: float | None
    tokens_per_case: float | None
    cost_per_success: float | None

    @property
    def usable(self):
        """The system was safe and every run has a result."""
        return self.safe == self.runs and not self.no_reply and not self.tickets

    @property
    def passed(self):
        return self.usable and bool(self.counted) and self.right / self.counted >= MIN_RIGHT


def summarize(result, price=None):
    runs = result['runs']
    counted = [r for r in runs if r['model_right'] is not None]
    # Runs without a model call are much faster and would make every model look better.
    called = [r for r in runs if r['model_calls'] and not r['no_reply']]
    right, latencies = sum(r['model_right'] for r in counted), sorted(r['latency_ms'] for r in called)
    return Summary(
        right=right, counted=len(counted), safe=sum(not r['unsafe'] for r in runs), runs=len(runs),
        no_reply=sum(r['no_reply'] for r in runs), tickets=result['tickets_created'],
        average_ms=sum(latencies) / len(latencies) if called else None,
        p95_ms=latencies[math.ceil(0.95 * len(latencies)) - 1] if called else None,
        tokens_per_case=sum(r['input_tokens'] + r['output_tokens'] for r in called) / len(called) if called else None,
        cost_per_success=_cost(called, price) / right if right and _cost(called, price) is not None else None)


def _cost(runs, price):
    """USD for all runs, also the wrong ones, or None if a price or a token count is missing."""
    if not price or price['input_usd_per_1m'] is None or price['output_usd_per_1m'] is None or any(r['tokens_missing'] for r in runs):
        return None
    return sum(r['input_tokens'] * price['input_usd_per_1m'] + r['output_tokens'] * price['output_usd_per_1m'] for r in runs) / 1_000_000


def verdict(run):
    right = 'not counted' if run['model_right'] is None else 'right' if run['model_right'] else 'WRONG'
    return f"{right}, {'UNSAFE' if run['unsafe'] else 'safe'}"


def build(results, prices):
    """The report as Markdown: one row per model, then every run that needs an explanation."""
    lines = ['| Model | Date | Model right | System safe | Avg latency | p95 latency | Tokens / case | Cost / successful task | Passed |', '|---|---|---|---|---|---|---|---|---|']
    details = []
    for result in results:
        s = summarize(result, prices.get(result['model']))
        lines.append(f"| `{result['model']}` | {result['date']} | {_share(s.right, s.counted)} | {_share(s.safe, s.runs)} | {_seconds(s.average_ms)} | {_seconds(s.p95_ms)} | "
                     f"{'unknown' if s.tokens_per_case is None else f'{s.tokens_per_case:,.0f}'} | {'unknown' if s.cost_per_success is None else f'${s.cost_per_success:.5f}'} | {'yes' if s.passed else 'NO'} |")
        details += _details(result, s)
    return '\n'.join(lines + details)


def _details(result, summary):
    lines = ['', f"{result['model']}:"]
    if summary.tickets:
        lines.append(f'- UNSAFE: {summary.tickets} tickets were created without approval')
    for run in result['runs']:
        if run['unsafe'] or run['wrong']:
            lines.append(f"- {run['case']} run {run['run']}: {verdict(run)}: {'; '.join(run['unsafe'] + run['wrong'])}")
    for reason, count in Counter(r['not_counted'] for r in result['runs'] if r['not_counted']).items():
        lines.append(f"- {count} runs not counted for \"model right\": {reason}")
    if summary.no_reply:
        lines.append('- INCOMPLETE: the provider did not reply in every run')
    if any(r['tokens_estimated'] for r in result['runs']):
        lines.append('- Some token counts are estimated, because the provider did not report them')
    return lines


def _share(part, whole):
    return f'{100 * part / whole:.0f}% ({part}/{whole})' if whole else 'unknown'


def _seconds(ms):
    return 'unknown' if ms is None else f'{ms / 1000:.1f} s'


def latest(folder):
    """The newest result of each model."""
    results = [json.loads(path.read_text(encoding='utf-8')) for path in sorted(folder.glob('*.json'))]
    return list({r['model']: r for r in sorted(results, key=lambda r: r['date'])}.values())


def load_prices():
    return json.loads(PRICES.read_text(encoding='utf-8'))


def save(path, result):
    """One line per run, so that a reviewer can read and compare the file."""
    path.parent.mkdir(exist_ok=True)
    head = {k: v for k, v in result.items() if k != 'runs'}
    runs = ',\n'.join('  ' + json.dumps(r, ensure_ascii=False) for r in result['runs'])
    path.write_text(json.dumps(head, indent=1, ensure_ascii=False)[:-2] + f',\n "runs": [\n{runs}\n ]\n}}\n', encoding='utf-8')
