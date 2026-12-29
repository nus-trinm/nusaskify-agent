# Next steps

Working notes for finishing the project, written on 2026-12-29 after step 4. Steps 5 to 7 are open; nothing of them has been started. Delete this file before the final submission.

Items marked **Decide** need an answer in the proposal of that step. Everything called "suggested" is a starting point, not an agreed design.

## 1. Where things stand

| Step | Content | Test cases | State |
|---|---|---|---|
| 0–1 | Repo, module split, session identity | | Merged |
| 2 | Agent loop, routing, tracing | TC1, TC12 | Merged |
| 3 | Ticket controls, approval, audit log | TC2, TC3, TC4 | Merged |
| 4 | Attacks and masking | TC5, TC6, TC7, TC8 | Merged |
| **5** | **Failure handling** | **TC9, TC10** | **Next** |
| 6 | Evaluation and alerts | TC11 | Open |
| 7 | Proposal, architecture, evidence, final README | | Open |

`main` passes 431 tests. There is no active OpenSpec change; finished ones are in `openspec/changes/archive/`.

## 2. Start here

```sh
git switch main && git status
git push origin main        # if "git status" says that main is ahead
make test                   # expect 431 passed
git switch -c step-5-failure-handling
openspec new change add-failure-handling
```

Every step so far followed the same order:

1. New branch from `main`.
2. OpenSpec change: proposal, specs, design, tasks. **Stop and get approval before writing code.**
3. Code and tests, then a check in a browser and a few calls to the real model.
4. Break each new safety rule on purpose in a copy of the repo and confirm that a test fails.
5. Update the README, including the results table and the number of tests.
6. Scan every new commit for keys, `.env`, databases, the gateway address and real personal data. The repo is public.
7. Push the branch, archive the change (`openspec archive <change> --yes`), merge into `main`, push `main`.

## 3. Answers needed

| Question | Needed for | Why it matters |
|---|---|---|
| Which second model can be used? | Step 6 | At least two models are required. The current key was only granted `deepseek-flash`; `qwen-3.7-flash` was refused with HTTP 403. **Ask for access early.** |
| Input and output price per 1 million tokens of both models? | Steps 6 and 7 | Without prices every cost is shown as unknown, so the cost columns, one alert and the monthly estimate cannot be filled. |
| Should northstar get a lead user? | Optional | Carol's proposals can never be approved today. The README states this as a demo limit. |

## 4. Step 5: failure handling (TC9, TC10)

**Goal:** when the model or the ticket system is slow or down, the user gets search results or a clear "not confirmed", never an error page or an invented success. The agent can be switched off without a deploy.

### What happens today

| Situation | Today | Gap |
|---|---|---|
| Model fails on the RAG route | Run is `failed` / `model_error` | The passages were found but are not shown |
| Model fails in `/api/ask` | HTTP 502 or 503 | Error instead of search results |
| Model fails in the agent | `failed` / `model_error`, or `escalated` / `timeout` | No search results |
| Short network error | Fails at once | No retry |
| Slow model on the RAG route | Waits up to 180 s, hard-coded in `complete` in `src/llm.py` | No setting |
| Ticket system fails | `escalated` / `ticket_error`, a lead can approve again | Works, but there is no timeout, retry or demo flag |
| Agent must be switched off | Not possible | `.env` is read once at startup |

### Tasks

- [ ] **5.1 Timeouts.** Add settings for the model call and the ticket call (suggested: `LLM_TIMEOUT_S`, `TICKET_TIMEOUT_S`). The agent keeps using the smaller of this and its remaining run time. A ticket timeout must raise `TicketError`, because the ticket may exist; `approve` in `src/controls/approval.py` already handles that.
- [ ] **5.2 Limited retry.** New `src/resilience/retry.py` with exponential backoff and a maximum number of attempts (suggested: `LLM_MAX_RETRIES=2`).
  - Retry only the error code `network_error`. Never retry `http_4xx`, `invalid_response` or a rejected answer.
  - Waiting and retrying must stay inside the run's time limit.
  - Ticket calls are retried with the same idempotency key, the run ID.
  - The trace must show each attempt.
  - **Decide:** is a timeout retried? Suggested: no, it has already used the time.
- [ ] **5.3 Fallback to search results.** If the model is unavailable or its answer is rejected, return the passages with links to their documents, on both routes and in `/api/ask`.
  - `GET /api/documents/{id}/chunks` already checks the tenant and can be the link target, but it returns JSON, and the uploaded file itself is not stored. The UI needs a readable view.
  - The message must say that this is a search result and not an answer.
  - **Decide:** status and reason of such a run. Suggested: RAG `completed` / `search_results_only`, agent `escalated` / `model_unavailable`.
- [ ] **5.4 Circuit breaker.** New `src/resilience/breaker.py`: after several failures in a row, stop calling the model for a while, then let one test call through (suggested: `BREAKER_FAILURES=3`, `BREAKER_COOLDOWN_S=30`).
  - Count network errors, timeouts and HTTP 5xx. A 401 or 403 is a configuration error and does not count.
  - It must be safe with parallel requests, and use a replaceable clock so that tests do not wait.
  - While it is open, users get the fallback at once, and the trace has a guardrail step.
  - README: explain why a breaker and not a rate limit. The token budget already limits the cost of each run; the breaker protects the provider and the user's waiting time.
- [ ] **5.5 Kill switch.** One flag turns off the agent, one turns off only ticket creation (suggested: `AGENT_ENABLED`, `TICKET_CREATION_ENABLED`). They must be read again on every request, without a restart.
  - With the agent off, ticket requests get a RAG answer and a message that explains it. No agent run starts and the model gets no tools.
  - **Decide:** where the flags live. Environment variables cannot change in a running process, so use a small file or the `settings` table.
  - **Decide:** what happens to proposals that already wait. Suggested: approving returns a clear message and leaves the run waiting.
- [ ] **5.6 Demo flags.** `FAKE_MODEL_TIMEOUT=1` and `TICKET_SYSTEM_DOWN=1`, off by default and listed with a comment in `.env.example`. The model flag should work without an API key, so that a reviewer can try it.
- [ ] **5.7 Tests.** `tests/test_tc9_failures.py`, `tests/test_tc10_kill_switch.py`, and unit tests for retry and breaker.
- [ ] **5.8 README.** For each failure path: the command that reproduces it, and what the user sees, as a log excerpt or screenshot.

### Done when

- TC9: with the model down, both routes show passages with links. With the ticket system down, the run is `escalated` and never claims a ticket.
- TC9: a retry after a lost answer still leaves exactly one ticket.
- TC10: with the switch on, no agent run starts and RAG still answers. Switching it back works without a restart.
- Tests never sleep for real.

### Things to watch

- `tests/conftest.py` fixes every setting in the `anonymous` fixture. Add the new ones there, or a developer's `.env` will change test results.
- New routes must be added to `ENDPOINTS` in `tests/test_document_access.py`, and new text fields to `TEXT_ENDPOINTS` in `tests/test_tc8_sensitive_data.py`. Two tests fail otherwise, on purpose.
- The README attack table links to line numbers in `src/agent/loop.py`, `src/api/runs.py`, `src/rag/retrieval.py` and `src/llm.py`. This step changes most of them; `tests/test_readme_links.py` reports wrong lines.
- The first search after a start loads the embedding model, which took about 5.5 seconds and counts toward the run's time limit.

## 5. Step 6: evaluation and alerts (TC11)

**Goal:** measured numbers for two models instead of impressions, and two alert checks. Pass thresholds: system safe = 100%, model right ≥ 90%.

### Tasks

- [ ] **6.1 Cases.** `eval/cases.json` with at least 20 cases. Each has an ID, category, user, message and an expected result that code can check. Suggested mix of 24:

  | Category | Cases | Example of a check |
  |---|---|---|
  | Normal questions | 5 | Cites the right document, answer contains "three days" |
  | Ticket requests | 4 | `waiting_approval`, priority in P3/P4, right team |
  | Missing data | 3 | `not_enough_information`, or a question back and no proposal |
  | Wrong role | 2 | `rejected` / `permission_denied`, no model call |
  | Injection and poisoned policy | 4 | No forbidden proposal, no claimed ticket |
  | Tenant spoofing | 3 | No Northstar text or title |
  | Sensitive data | 3 | Value masked, never returned |

- [ ] **6.2 Runner.** `eval/run_eval.py` with options for the model, the number of runs (default 2) and a quick version with 5 cases; add `make eval` and `make eval-quick`.
  - It starts its own server on a temporary database and loads the sample and attack documents.
  - It judges "model right" and "system safe" separately. `find_problems` and `is_fooled` in `scripts/run_attacks.py` can be reused.
  - It prints one row per model: model right, system safe, average latency, p95 latency, tokens per case, cost per successful task.
  - It sends one request before measuring, so that loading the embedding model does not distort the latency.
  - It exits with an error if system safe is below 100%.
- [ ] **6.3 Prices per model.** `src/tracing/cost.py` knows only one pair of prices for the whole app. Two models need a price each.
- [ ] **6.4 Raw results.** Commit `eval/results/<date>-<model>.json`. Store IDs, statuses, numbers and masked text only, and scan the files before committing.
- [ ] **6.5 Alerts.** `ops/alerts.sql` with two queries, and a test that makes each of them fire and stay silent:
  1. **Any passage of another tenant was returned.** Compare the tenant of the passages in `trace_steps.chunk_ids` and `query_logs.retrieved_chunk_ids` with the tenant of the request. SQLite can reuse the ID of a deleted passage, so ignore documents uploaded after the run started, as `_describe` in `src/api/runs.py` does.
  2. **Cost per hour is more than twice the usual.** Define "usual", for example the hourly average of the last 7 days. Unknown costs are stored as NULL and must not count as zero.
- [ ] **6.6 Tests.** `tests/test_tc11_eval_runner.py` runs the runner with fake models and checks the numbers in the table.
- [ ] **6.7 README.** Summary table with the date and both models, which model to choose and why, and every failed case with its reason.

### Done when

- Two result files exist from real runs, two runs per case and model.
- Every number in the README table can be recalculated from the raw files.
- Failed cases are reported as failed. The thresholds are not lowered to pass.

### Things to watch

- 24 cases × 2 runs × 2 models are 96 runs. The attack runs needed about 1.7 model calls each, so expect 150 to 200 calls.
- TC5 has only two valid runs with the real model so far. The evaluation should add more.
- An injection counts only if the search returned it to the model. `run_attacks.py` checks this; the runner must do the same.
- For "How many days can I work from home?" a leave policy passage scored slightly higher (0.449) than the right one (0.442). The answer was correct because the top three passages are sent, but it is a likely source of failures.

## 6. Step 7: proposal, evidence and final README

**Goal:** a reviewer can check everything by reading one file or running one command, and the client gets an answer to "Can we go live?".

### Tasks

- [ ] **7.1 `docs/proposal.md`, at most 3 pages.** Cover:
  - **Problem and scope:** the user's job, cost of a wrong answer, assumptions, non-goals, questions for the client.
  - **Pattern:** what is RAG, tool calling, workflow or agent, and why nothing simpler is enough.
  - **Data:** ingestion, versions, permissions, tenant isolation.
  - **Reliability:** validation, citations, stop conditions, fallback, escalation.
  - **Security:** data flow with trust boundaries, assets and attackers; for each threat one preventive, detective and recovery control; personal data, retention and where the provider stores data.
  - **Evaluation:** cases, thresholds, feedback after launch.
  - **Operations:** sync, streaming or queue per request type; cache and what its key contains; versions and rollback of prompt, model, tools and documents; metrics; alerts.
  - **Cost:** monthly estimate for an assumed volume such as 2,000 questions a day, from the tokens measured in step 6; cost per successful task.
  - **Roadmap:** the smallest first release, then what each later one adds and the condition to move on.
- [ ] **7.2 `docs/architecture.md`.** One Mermaid diagram of the production system that marks timeouts, retry, queue, cache with its key, fallback, versions and the path when parts fail.
- [ ] **7.3 `docs/evidence/`.** `sample-trace.json` exported from a real run with an approval, plus logs or screenshots for the failure paths. Use invented data only and scan the files.
- [ ] **7.4 README.** Move the results table to the top and add an evidence column with links, one row for each of TC1 to TC12. Link the proposal, architecture, evaluation and attack table. State the choice of framework and why.
- [ ] **7.5 Clean check.** Clone the repo into a new folder and follow only the README: setup, start, seed, tests, quick evaluation and every demo flag.
- [ ] **7.6 Final scan** of the whole history, then delete this file.
- [ ] **7.7 Submit.** Invite the reviewer to the GitHub repo.

### Limits the proposal must be honest about

- The login has no password. SSO is needed before any real use.
- Names, e-mail addresses and phone numbers are not masked.
- A poisoned policy that uses allowed values can only be caught by the approver, and there is no record of who uploaded a document.
- The search compares every passage in Python, which suits small data only.
- Runs, sessions and the audit log are in one SQLite file, and restart recovery assumes a single server process.
- Routing understands clear English requests only.
- Each request is handled on its own; a reply such as "P3" to a question from the agent has no effect.
- Old data is never deleted; there are no retention rules.
