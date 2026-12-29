# Design

## Context

For the motivation, see proposal.md, Why. Constraints from the current code:

- `retrieval.retrieve(tenant_id, request)` needs a list of document IDs. The agent has no such list, because the user may not have selected anything.
- `llm.llm_chat(prompt)` returns only text. The agent also needs tool calls and token usage.
- Existing tests replace `llm.llm_chat`, `retrieval.retrieve` and `embedding.embed`, so those names and signatures must stay.
- There is no `.env` in the repo directory yet, so tool calling on the LLM gateway is untested.

## Goals / Non-Goals

**Goals:**

- A reviewer can read the whole agent loop in one short file and see where each limit is checked.
- Step 3 can add its checks between "the model proposed a ticket" and "the proposal is stored" without changing the loop.

**Non-Goals:**

- Permission and argument checks, approval, the ticket table and the audit log (step 3). Until then a viewer can produce a proposal, but nothing can turn a proposal into a ticket.
- Masking sensitive data and the attack documents (step 4). `/api/ask` still writes full questions to `query_logs`.
- Retries, fallback, circuit breaker and kill switch (step 5).
- Streaming, background execution and conversation history between runs.

## Decisions

### 1. Own agent loop

`src/agent/loop.py` calls the model, runs the requested tool and repeats. With two tools and one stopping action the loop is short, and every limit is an explicit line of code.

- *OpenAI Agents SDK or LangGraph:* they provide pause and resume, but step 3 stores the proposal and continues in code without calling the model again, so that feature is not needed.

### 2. Native tool calling, isolated in the LLM client

`llm.complete(messages, tools, max_tokens, timeout)` returns one `ModelReply` with text, tool calls and usage. `llm_chat` becomes a thin wrapper around it. The first task sends one tool-calling request to the gateway.

If the gateway does not support tools, only `llm.complete` changes: it describes the tools in the prompt and asks for JSON, which the app already does for answers. The loop, the specs and the other tasks stay the same.

*Result on 2026-12-29:* with `deepseek-flash`, the gateway supports tool calling and reports token usage, so the alternative is not needed. The gateway refused the earlier default model, `qwen-3.7-flash`, for the key in use (HTTP 403, model blocked), so `deepseek-flash` is now the default.

With the first prompt (`agent-v1`), the real model often described the ticket in text instead of calling `create_ticket`: 5 of 9 clear requests produced a proposal. The other runs ended as `no_proposal`, so nothing false was reported. `agent-v2` says that only the tool call reaches the approver; 9 of 9 clear requests then produced a proposal, and 2 of 2 requests without a problem description got a question back. This is a small sample; the eval in step 6 measures it properly.

### 3. Routing with patterns, not a model

`src/agent/router.py` has `choose_route(message)`. It returns `agent` when the message contains a creation verb (open, create, raise, file, log, submit) that applies to a ticket noun (ticket, incident, support request), unless it is phrased as a how-to or policy question. Everything else returns `rag`.

- *Model-based classifier:* understands more phrasings, but adds a call, latency and cost to every question, and can be fooled by the text it classifies.
- *Always use the agent:* simple questions would become slower and more expensive, and would reach the write tool for no reason.

A missed ticket request costs the user one rephrasing. A wrong `agent` route costs money and creates approval work. That is why unclear requests use RAG. The rule covers English only and the README says so.

### 4. The user's scope is bound to the tools before the loop starts

`tools.Toolbox(tenant_id, document_ids)` holds the tenant and the allowed document IDs before the model sees any tool. The model only supplies `query`. `retrieval.allowed_document_ids(tenant_id, selected)` returns the valid documents of the tenant, limited to the selection. `search_docs` applies the same minimum score as `/api/ask`.

Extra arguments for `search_docs` are dropped and recorded as a guardrail step. `create_ticket` arguments are checked for presence and type only and are never corrected.

### 5. Status is decided by code

| What happened | Status | Reason |
|---|---|---|
| RAG answered | `completed` | |
| RAG found not enough information | `completed` | `not_enough_information` |
| Agent proposed one ticket | `waiting_approval` | |
| Agent ended with text only | `escalated` | `no_proposal` |
| Several tickets in one reply | `escalated` | `multiple_tickets` |
| A limit was reached | `escalated` | `max_turns`, `timeout` or `token_budget` |
| Model unavailable or reply unusable | `failed` | `model_error` |
| Document search failed, for example because the embedding model cannot load | `failed` | `search_error` |
| Unexpected error in the app; the request itself returns 500 | `failed` | `internal_error` |
| Server stopped during the run | `failed` | `interrupted` |

The response has a `message` written by code from this table. The model's own text is returned separately as `agent_message` and labeled unverified in the UI. An agent run can become `completed` only in step 3, when a ticket ID exists.

`POST /api/agent/runs` returns 201 with the run in any of these states, because the run was recorded even if it failed.

### 6. How the limits work

| Setting | Default | Check |
|---|---|---|
| `AGENT_MAX_TURNS` | 5 | Before each model call |
| `AGENT_TIMEOUT_S` | 60 | Before each model call and after each reply; the remaining time is also the HTTP timeout |
| `AGENT_TOKEN_BUDGET` | 8000 | Before each model call; input plus output of all turns. The output of each call is capped at the remaining budget |

If the provider reports no usage, tokens are estimated as characters divided by 4 and marked as estimated.

### 7. Steps are recorded where the work happens

`src/tracing/runs.py` keeps the active run in a `ContextVar`. `llm.complete`, `retrieval.retrieve` and the tools record a step if a run is active, so a new caller cannot forget to trace. Calls from `/api/ask` have no active run and record nothing. The `rag` route of a run uses the same retrieval and answer functions but does not write to `query_logs`, which stores full questions. Each step is committed immediately, so a crash leaves a partial trace.

```
agent_runs   id, username, tenant_id, route, status, reason, model, prompt_version,
             message_length, proposal, source_chunk_ids, created_at, finished_at
trace_steps  run_id, step, type, name, latency_ms, input_tokens, output_tokens,
             tokens_estimated, cost, chunk_ids, error, summary
```

`type` is `model`, `retrieval`, `tool`, `approval` or `guardrail`. Summaries are built from fixed templates with counts and IDs, never from message or document text. `source_chunk_ids` on the run gives step 3 the documents behind a proposal, and `chunk_ids` on each step lets step 6 check for passages of another tenant. Run IDs are random UUIDs.

A message hash was considered and rejected: a short message or a card number can be recovered from a plain hash by trying values.

### 8. Cost

`LLM_PRICE_INPUT_PER_1M` and `LLM_PRICE_OUTPUT_PER_1M` hold the price of `LLM_MODEL` in USD. If either is empty, the cost is stored as NULL and shown as unknown.

## Risks / Trade-offs

- [The gateway may not support tool calling] → Test it first; decision 2 has the alternative.
- [The pattern rule misses unusual phrasings] → They get a RAG answer. The eval in step 6 includes such cases.
- [One call can exceed the token budget, because input size is known only after the reply] → The excess is limited to one call, and tool results hold at most three passages of 1,200 characters.
- [HTTP timeouts apply per network operation, so a slow reply can end after the total limit] → The deadline is checked again after each reply, and a late proposal is discarded.
- [A request stays open for up to 60 seconds] → Acceptable for a demo; the final proposal covers background execution.
- [A proposed title can contain sensitive text from the user] → Known gap until step 4 masks the message before the model sees it. Use fake data until then.

## Migration Plan

The two new tables are created with `CREATE TABLE IF NOT EXISTS`, so an existing `data.db` keeps working. At startup, runs left in `running` become `failed` with reason `interrupted`; this assumes a single server process. To roll back, revert the branch; the extra tables do not affect the old version.
