# Design

## Context

For the motivation, see proposal.md, Why. Facts from the current code:

- A measurement against a local server that sends a blank line every 0.4 s: with a timeout of 1 s, the call returned after 4.9 s. The HTTP timeout limits the gap between two pieces of data, not the whole call.
- On the RAG route the passages are already known when the model fails, but they are dropped with the exception.
- The agent needs the model before its first search, so with the model down it has found nothing.
- `.env` is loaded once at startup.
- Ticket creation is already safe to repeat with the run ID as key, and a missing ID already ends as `ticket_error`.

## Goals / Non-Goals

**Goals:**

- All failure rules are in `src/resilience/`, one small module each.
- Each failure path can be reproduced with one command.

**Non-Goals:**

- A second model as fallback. It would need its own evaluation (step 6).
- A queue, streaming, or a breaker shared by several server processes.
- Stopping agent runs that are already in progress when a switch changes. They end within `AGENT_TIMEOUT_S`, and a waiting proposal creates nothing by itself.

## Decisions

### 1. Settings

| Setting | Default | Meaning |
|---|---|---|
| `LLM_TIMEOUT_S` | 30 | Whole time of one attempt to call the model |
| `TICKET_TIMEOUT_S` | 5 | Whole time of one attempt to create a ticket |
| `MAX_RETRIES` | 2 | Extra attempts after a network error, for both systems |
| `RETRY_BACKOFF_S` | 0.5 | First pause; it doubles each time and varies a little |
| `BREAKER_FAILURES` | 3 | Failed calls in a row that open the breaker |
| `BREAKER_COOLDOWN_S` | 30 | Pause before a test call |

In the worst case, a question waits about one `LLM_TIMEOUT_S` plus the short network retries. An agent run stays below `AGENT_TIMEOUT_S`.

### 2. A real time limit

Both calls run in a helper thread, and the caller stops waiting when the time is over. Connecting to the model has its own limit of 5 s, and a failed connection counts as a network error, not as a timeout.

- *Reading the model reply piece by piece and checking the time after each piece:* closes the connection at once, but does not cover a provider that sends its headers slowly, and the ticket call would still need a thread.

A ticket thread may still finish and create the ticket. That is the "lost answer" of a real external system, and approving again finds the ticket by its key.

### 3. Retry only when nothing was started

| Error | Retry? | Reason |
|---|---|---|
| Connection failed or broke | yes | Usually short, and quick to notice |
| Timeout after connecting | no | The time is used up, and the provider may still be working on the first request |
| HTTP 429 and 5xx | no | The provider answered that it has a problem; the breaker handles this |
| HTTP 4xx, unusable reply | no | The same request gives the same result |

Each attempt is its own trace step.

### 4. Status of a run with search results

`escalated` with reason `model_error`, on both routes. The user has to read the passages, so the request is not finished.

- *`completed` with a special reason:* success rates and "cost per successful task" would then count outages as successes.
- *`failed` as today:* would hide that the user did get something useful.

An agent run that hits its own time limit keeps the reason `timeout` and also gets search results. The search uses the user's masked message and the same document scope. It runs locally and needs no model. Passages below `RETRIEVAL_MIN_SCORE` are not shown.

### 5. Links

Every passage gets `link: /documents/{id}#chunk-{id}`. The page is a static shell without data; it loads the text from `/api/documents/{id}/chunks`, which already checks the session and the tenant. The original file is not stored, so the page shows the extracted text and says so.

### 6. Circuit breaker, not a rate limit

The token budget already limits what one run can cost. What is missing is protection while the provider is down: without a breaker, every user waits for the full timeout and the provider gets even more requests.

The breaker counts calls, not attempts, so one user with three failed attempts does not open it. A timeout counts only if the call had the full `LLM_TIMEOUT_S`; a run that had two seconds left says nothing about the provider. A response such as 403 shows that the provider is reachable, so it closes the breaker after a test call. The state is in memory, is protected by a lock and is empty after a restart.

### 7. Switches are read from `.env` on every request

`src/resilience/switches.py` reads four names: `AGENT_ENABLED`, `TICKET_CREATION_ENABLED`, `FAKE_MODEL_TIMEOUT` and `TICKET_SYSTEM_DOWN`. A variable set when the server was started wins, as for all other settings; otherwise the current content of `.env` counts. So `FAKE_MODEL_TIMEOUT=1 make run` works, and so does editing the file while the server runs.

- *A table in the database with commands to change it:* works too, but then the switches are not in `.env.example`, and a broken database would take the kill switch with it.

A missing value means the default. An unclear value turns the agent or ticket creation off, and leaves the demo flags off.

### 8. Two switches

Turning off the agent handles a misbehaving model. Turning off ticket creation handles a problem in the ticket system or a wave of bad proposals, so it must also stop approvals. The check runs in the transaction that claims the run, before anything is changed, and only for runs that can still be approved.

### 9. Cost of a failed call

A call that timed out or returned an unusable reply has no token count, but the provider may charge for it. The cost of such a run is shown as unknown, not as zero.

## Risks / Trade-offs

- [Search results can look like an answer] → They have their own heading, and the message says that the model did not answer.
- [`/api/ask` no longer returns an error when the model fails] → Clients must check `status`. One test from the original project expects 502 for an invented citation and has to change.
- [A helper thread can outlive its request] → A ticket thread only holds one insert with a unique key. A model thread ends when the provider stops sending, and the breaker limits how many there are. Neither blocks a shutdown.
- [Each server process has its own breaker] → Accepted for a demo with one process; the final proposal covers several.
- [A variable set at startup cannot be switched off through `.env`] → The README recommends `.env` for the switches.

## Migration Plan

No schema change. Runs saved as `failed` with `model_error` keep their status. To roll back, revert the branch.
