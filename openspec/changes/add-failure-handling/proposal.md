# Proposal

## Why

When the model is down, a user gets an error message although the search has already found the right passages. A slow model can hold a request far longer than the configured time, and nobody can switch the agent off without a restart. This change makes every failure end in something useful or in a clear "not confirmed".

## What Changes

- Model and ticket calls get a time limit that covers the whole call.
- A model or ticket call that fails on the network is tried again a few times with growing pauses. Nothing else is retried.
- If the model gives no usable answer, the user gets the passages the search found, with links to the documents.
- After several failures in a row, a circuit breaker stops calling the model for a while. Users get search results at once instead of waiting.
- Two switches turn off the agent, or all ticket creation, from the next request on and without a restart. Ticket requests are then answered with RAG.
- Two demo flags reproduce a model timeout and a broken ticket system, the first one without an API key.
- A document page in the UI shows the text a link points to.
- **BREAKING**: a run without a usable model reply ends as `escalated` instead of `failed`, and `/api/ask` returns search results with status 200 instead of an error 502 or 503.

## Capabilities

### New Capabilities

- `failure-handling`: time limits, retries, fallback to search results, circuit breaker and demo flags.
- `kill-switch`: what each switch stops, how fast it works and what the user is told.

### Modified Capabilities

- `agent-runs`: a missing model reply is no longer a failed run, because the user still gets search results.
- `run-tracing`: the cost of a model call that timed out is unknown, not zero.

## Impact

- **Code:** new `src/resilience/`; changes to `src/llm.py`, `src/rag/`, `src/agent/`, `src/controls/approval.py`, `src/tickets/`, `src/api/`, `static/` and `scripts/run_attacks.py`.
- **API:** passages get a `link` field. Run responses get a `notice` field. `/api/ask` gets the status `search_results_only`.
- **Settings:** time limits, retries, breaker, switches and demo flags in `.env.example`.
- **Database:** no change.
- **Dependencies:** no new libraries.
