# Tasks

## 1. LLM client

- [ ] 1.1 Add `scripts/check_tool_calling.py`, which sends one tool-calling request with the settings in `.env` and prints only whether tools and token usage are supported; verify by running it against the gateway and record the result, without the URL, in design.md decision 2
- [x] 1.2 Add `llm.complete` with tool calls, usage, `max_tokens` and timeout, and make `llm_chat` use it; verify with `tests/test_llm.py` covering tool calls, missing usage and API errors, and that the 47 existing tests still pass

## 2. Run tracing

- [x] 2.1 Add the `agent_runs` and `trace_steps` tables and mark interrupted runs at startup; verify with a test that restarts the app while a run is `running`
- [x] 2.2 Add `src/tracing/` with the active run, step recording, cost and totals, and record steps in `llm.complete` and `retrieval.retrieve`; verify with `tests/test_tracing.py` covering order, failed steps, estimated tokens, unknown price and that `/api/ask` records nothing
- [x] 2.3 Add the price settings to `.env.example` with comments; verify the cost of a run against a hand-calculated value in a test

## 3. Routing

- [x] 3.1 Add `choose_route`; verify with `tests/test_routing.py`, a table of at least 20 messages including how-to questions, problem descriptions and another language
- [x] 3.2 Add a README section with the RAG-versus-agent rule, its reason and its limits; verify that every example in it is also in the test table

## 4. Agent

- [x] 4.1 Add `retrieval.allowed_document_ids` and the two tools; verify with `tests/test_agent_tools.py` covering another tenant's IDs, expired documents, extra arguments, unknown tools and missing arguments
- [x] 4.2 Add the versioned prompt and the loop with its three limits; verify with `tests/test_agent_loop.py` covering every row of the status table in design.md decision 5
- [x] 4.3 Add `AGENT_MAX_TURNS`, `AGENT_TIMEOUT_S` and `AGENT_TOKEN_BUDGET` to `.env.example` with comments; verify with tests that change each value

## 5. API and UI

- [x] 5.1 Add the three run endpoints and their visibility rule; verify with `tests/test_runs_api.py` for alice, bob, carol and dave, and add the endpoints to the existing session check
- [x] 5.2 Add `tests/test_tc1_rag_only.py` and `tests/test_tc12_trace.py`; verify that TC12 searches the whole database file for a unique phrase from the message
- [x] 5.3 Connect the question form to the new endpoint and show the route, status, proposal, sources and trace; verify in a browser for a question, a ticket request and a model error
- [x] 5.4 Update the README with the endpoints, limits, status table and trace fields; verify by running each new command

## 6. Overall checks

- [x] 6.1 Disable each limit, the tenant scope and the visibility rule one at a time in a copy; verify that the tests fail for each
- [ ] 6.2 Run one question and one ticket request against the real model and read the traces; verify the token counts are reported by the provider, or record the limitation in the README
- [x] 6.3 Scan every commit on the branch; verify that there are no keys, `.env` files, databases or internal URLs
