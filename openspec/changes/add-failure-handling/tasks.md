# Tasks

## 1. Building blocks

- [x] 1.1 Add the settings and `src/resilience/switches.py`; verify precedence, a change without restart, missing and unclear values in `tests/test_switches.py`
- [x] 1.2 Add `src/resilience/retry.py`; verify with a fake clock which errors are repeated, the pauses, the maximum and the remaining time, without real waiting
- [x] 1.3 Add `src/resilience/breaker.py`; verify opening, the pause, a single test call with parallel requests, and which errors count

## 2. Model and ticket calls

- [x] 2.1 Limit the whole time of a model call; verify against a local server that sends blank lines and one that refuses connections
- [x] 2.2 Connect retry and breaker to `llm.complete`; verify the trace steps, the time limit of a run and that masking still applies to every attempt
- [x] 2.3 Add the time limit and retries for ticket creation; verify a slow system, a late ticket and an unreachable system, with exactly one ticket after approving again

## 3. Fallback

- [x] 3.1 Return search results on the RAG route, in the agent and in `/api/ask`; verify every scenario of the spec, the tenant scope and that no rejected answer text is returned
- [x] 3.2 Add links and the document page; verify in a browser that the passage is marked, that carol sees no text and that document text is never run as HTML
- [x] 3.3 Show search results, notice and links in the UI; verify in a browser with the model down
- [x] 3.4 Adapt `scripts/run_attacks.py` to the new status; verify that a model that is down is still reported as unknown

## 4. Kill switch and demo flags

- [x] 4.1 Connect both switches to routing and approval; verify with `tests/test_tc10_kill_switch.py`, including off and on again in one server process
- [x] 4.2 Add the demo flags; verify that nothing is sent to the provider and that no API key is needed

## 5. Assignment cases and documentation

- [x] 5.1 Add `tests/test_tc9_failures.py` for a model timeout and a broken ticket system; verify that no response claims a success
- [x] 5.2 Describe each failure path in the README with its command and what the user sees, explain the breaker, and update the statuses, settings, results and line links; verify by running each command as written

## 6. Overall checks

- [x] 6.1 Disable the total time limit, the retry rule, the breaker, the fallback, each switch and the same-key rule one at a time in a copy; verify that the tests fail for each
- [x] 6.2 With the real model, ask one question and request one ticket, then repeat both with the demo flags and switches; record the results
- [x] 6.3 Scan every commit on the branch; verify that there are no keys, `.env` files, databases, internal URLs or real personal data
