# Proposal

## Why

NUSAskify can answer questions but cannot act on them. This change adds an agent that searches the user's documents and proposes a ticket, with hard limits on what one run may consume and a trace that shows every step it took.

## What Changes

- Add an agent with two tools: `search_docs(query)` and `create_ticket(title, priority, assignee)`.
- `create_ticket` only records a proposal in this change. The run stops with status `waiting_approval`; no ticket system exists yet and nothing can create a ticket. Permission checks, argument checks, approval and ticket creation come in step 3.
- Add `POST /api/agent/runs`, which chooses plain RAG or the agent with a rule in code. Unclear requests use RAG.
- Limit each agent run with `AGENT_MAX_TURNS`, `AGENT_TIMEOUT_S` and `AGENT_TOKEN_BUDGET`.
- Record every run and each of its steps with latency, tokens and cost, without storing questions, prompts or document text.
- Add `GET /api/agent/runs/{id}` and `GET /api/agent/runs/{id}/trace`, visible to the requester and to a lead of the same tenant.
- The question form in the web UI uses the new endpoint and shows the route, the run status, the proposal and the trace.
- `/api/ask` and `/api/search` do not change.

## Capabilities

### New Capabilities

- `request-routing`: which requests plain RAG answers and which start the agent.
- `agent-runs`: what the agent can do, its tools and limits, how a run ends, and who can see it.
- `run-tracing`: what is recorded for each run and what must never be recorded.

### Modified Capabilities

None. The new endpoints follow the existing `session-identity` and `document-access` requirements.

## Impact

- **Code:** new `src/agent/`, `src/tracing/` and `src/api/runs.py`; changes to `src/llm.py`, `src/rag/`, `src/db.py`, `src/config.py`, `static/`, `README.md` and `.env.example`.
- **Database:** adds the `agent_runs` and `trace_steps` tables; existing tables do not change.
- **External systems:** the LLM gateway must support tool calling. This has not been tested yet; it is the first task.
- **Dependencies:** no new libraries. The agent loop is our own code.
