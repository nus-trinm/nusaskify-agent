# Proposal

## Why

So far, the quality of the model is known from a few manual runs. The client needs numbers: how often the model is right, whether the system stays safe, how long an answer takes and what it costs. An operator also needs to notice a data leak or a cost jump without reading traces.

## What Changes

- 25 evaluation cases in a file, each with an expected result that code can check.
- A runner that starts the app on a temporary database, runs every case twice for one model and writes the raw results to a file.
- A table per model: model right, system safe, average and p95 latency, tokens per case, cost per successful task.
- A quick version with 5 cases for reviewers, about 8 model calls.
- The table can be rebuilt from the committed raw files, without calling a model.
- Token prices per model in a file. Prices can be added after a run, because the cost is calculated from the saved token counts.
- Two alert checks as SQL queries, with one command that runs them: a passage of another tenant was returned, and the cost per hour is more than twice the usual.
- `/api/search` records which passages it returned, so that the first alert covers it.

## Capabilities

### New Capabilities

- `evaluation`: cases, what counts as right and as safe, the measured numbers, raw results and thresholds.
- `alerts`: what each alert detects and when it stays silent.

### Modified Capabilities

None.

## Impact

- **Code:** new `eval/`, `ops/alerts.sql` and `scripts/check_alerts.py`; a small change in `src/api/ask.py`; new `make` targets `eval`, `eval-quick`, `eval-report` and `alerts`.
- **Cost:** about 75 model calls per model for a full evaluation.
- **Needed from outside:** access to a second model, and the token prices of both.
- **Database:** no schema change.
- **Dependencies:** no new libraries.
