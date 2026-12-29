# NUSAskify Agent

A demo assistant that answers questions from internal policies and proposes support tickets. A ticket proposal waits for approval; approval and ticket creation are not implemented yet.

Log in as a demo user, upload PDF/DOCX files, select documents of your tenant, and get answers with sources. The sample documents are fictional and contain no real company information.

## Users and identity

| User | Tenant | Role | Read and ask | Upload and delete documents |
|---|---|---|---|---|
| alice | acme | support | yes | yes |
| bob | acme | viewer | yes | no (403) |
| carol | northstar | support | yes | yes |
| dave | acme | lead | yes | yes |

**The login is simulated and has no password**: anyone who can open the app can log in as any demo user. What it demonstrates is that identity comes from the server, not from the client:

- `POST /api/login` creates a session and sends a random token in an `HttpOnly`, `SameSite=Strict` cookie. The database stores only the SHA-256 hash of the token.
- [`current_user`](src/controls/identity.py) looks up the user, tenant and role from the session on every request. Any tenant, user or role in a header, parameter, request body or question is ignored.
- [`check_document_write`](src/controls/check_permission.py) runs in code before a document is processed or deleted.
- Sessions survive a server restart and expire after `SESSION_TTL_HOURS`.

## RAG or agent

`POST /api/agent/runs` takes every message from the UI. [`choose_route`](src/agent/router.py) picks the route in code, without calling a model:

| Request | Route | Example |
|---|---|---|
| Clear request to create a ticket | Agent | `Please open a ticket: the VPN disconnects every hour` |
| Clear request to create a ticket | Agent | `Can you raise an incident about the payment errors?` |
| Question about tickets | RAG | `How do I open a ticket?` |
| Question | RAG | `How many days can I work from home?` |
| Problem without a request | RAG | `The VPN is broken` |

- **Why a rule:** a question needs one search and one model call. The agent makes several calls and holds the tool that proposes tickets, so it runs only when that tool is needed. A model-based classifier would add cost and latency to every question and could be fooled by the text it classifies.
- **Why unclear requests use RAG:** a missed ticket request costs the user one rephrasing. A wrong agent run costs money and gives an approver useless work.
- **Limits:** the rule understands English only and misses unusual phrasings; those requests get a RAG answer. `/api/ask` is still available and always uses RAG.

## Agent runs

The agent loop is our own code ([src/agent/loop.py](src/agent/loop.py)) rather than a framework: there are two tools and one stopping action, and every limit is one visible line.

- `search_docs(query)` searches only the valid documents of the user's tenant, limited to the selected ones if there are any. The model cannot change this scope.
- `create_ticket(title, priority, assignee)` stores a proposal and stops the run. **Nothing creates a ticket yet.** Permission checks, argument checks and approval are not implemented yet either, so a viewer can also produce a proposal.

| Setting | Default | What it limits |
|---|---|---|
| `AGENT_MAX_TURNS` | 5 | Model calls in one run |
| `AGENT_TIMEOUT_S` | 60 | Total seconds of one run |
| `AGENT_TOKEN_BUDGET` | 8000 | Input plus output tokens of one run. The last call can exceed it, because the input size is known only after the reply |

Code decides the status of a run and writes the message the user sees. Text from the model is returned separately and labeled as unverified.

| Status | Reason | Meaning |
|---|---|---|
| `completed` | | RAG answered with citations |
| `completed` | `not_enough_information` | The documents do not answer the question |
| `waiting_approval` | | The agent proposed one ticket |
| `escalated` | `no_proposal` | The agent ended without a proposal, even if it claims that a ticket exists |
| `escalated` | `multiple_tickets` | The agent proposed several tickets in one reply |
| `escalated` | `max_turns`, `timeout`, `token_budget` | The run reached a limit |
| `failed` | `model_error`, `search_error` | The model or the document search did not work |
| `failed` | `interrupted`, `internal_error` | The server stopped, or an unexpected error occurred |

## Traces

`GET /api/agent/runs/{id}/trace` lists every step of a run with its latency, tokens and cost, followed by totals split into retrieval, model, tool and approval wait. The UI shows the same trace under each result. Only the requester and a lead of the same tenant can read a run; everyone else gets 404.

- Traces hold no question, prompt, model reply, search query or document text, only IDs, counts and fixed phrases. The one exception is the proposed ticket, which an approver has to read.
- Answers are therefore returned once and not saved with the run.
- Tokens come from the provider. If it reports none, they are estimated as characters divided by 4 and marked as estimated.
- Set `LLM_PRICE_INPUT_PER_1M` and `LLM_PRICE_OUTPUT_PER_1M` to get a cost. Without them the cost is unknown, not zero.

## Code layout

| Path | Content |
|---|---|
| [src/main.py](src/main.py) | Creates the app and connects the routers |
| [src/api/](src/api) | Login, document, search, question and run endpoints |
| [src/agent/](src/agent) | Routing rule, agent loop, tools, prompt and status messages |
| [src/controls/](src/controls) | Identity and permission checks |
| [src/tracing/](src/tracing) | Runs, trace steps and cost |
| [src/rag/](src/rag) | Parsing, chunking, embedding, retrieval and answers |
| [src/llm.py](src/llm.py), [src/db.py](src/db.py), [src/config.py](src/config.py) | LLM client, database schema, settings |
| [tests/](tests) | Tests with fake models |
| [openspec/](openspec) | Specs and change proposals |

## Analysis and choices

- **Backend/API:** Python 3.10+, FastAPI, Swagger UI (`/docs`).
- **Frontend:** plain HTML/CSS/JavaScript, calling the same origin.
- **Vector store:** SQLite stores vectors as JSON in the `chunks` table. SQL filters by tenant, document and validity date **before** Python computes cosine similarity and takes the top-k. This is exact search, which suits small data; there is no ANN index, so it will be slow on large data. The SQLite indexes `doc_scope` and `chunk_document` are metadata indexes, not vector indexes.
- **Models:** Sentence Transformers runs `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` locally for both questions and chunks; an OpenAI-compatible API (`qwen-3.7-flash`) generates the answers. The question and the selected chunks are sent to the LLM provider, so use non-sensitive documents only. The vector dimension is taken from the model and stored with the model name; requests are rejected if the model or dimension does not match existing data. Changing the model requires a new database and re-ingestion.
- **Thresholds:** the default cosine score required of the top-ranked chunk is `0.30`; the default semantic split threshold is `0.55`, with at most 1,200 characters per chunk. These are illustrative values that need calibration on a real evaluation set; a high cosine score does not prove that an answer is correct.

### Flow

```mermaid
flowchart LR
  U[Upload PDF / DOCX + metadata] --> P[Parse text]
  P --> S[Split sentences / paragraphs]
  S --> E[Embed pieces]
  E --> C[Split at low adjacent cosine or size limit]
  C --> V[Embed chunks]
  V --> DB[(SQLite documents + chunks + vectors)]
  Q[Question + session tenant + selected IDs] --> F[SQL filter tenant, IDs, validity]
  DB --> F
  F --> R[Embed question, cosine, top-k]
  R --> T{Score sufficient?}
  T -- No --> N[Not enough information]
  T -- Yes --> L[Chat model with retrieved chunks]
  L --> X[Validate citation IDs]
  X --> A[Answer + citations + retrieved chunks]
```

Structure-based chunking runs alongside semantic chunking, splits by paragraph and stores its own vectors; pass `strategy: "structure"` to `/api/search` to compare it with the default `"semantic"`. Semantic chunking uses the cosine similarity between each pair of adjacent sentences/paragraphs, not just length. When a paragraph covers two topics, semantic chunking can split it and improve precision; structure-based chunking keeps more continuous context and does not depend on embeddings, but it can mix topics. Actual results depend on the model and threshold; there is no benchmark with the local embedding model on this machine yet. For example, one test has the paragraph "Remote work three days. Annual leave eighteen days."; with fake embeddings, semantic chunking splits it into 2 chunks and structure-based chunking keeps 1 chunk. This tests the algorithm and is not evidence of retrieval quality with the real model.

### Data model

```mermaid
erDiagram
  DOCUMENTS ||--o{ CHUNKS : contains
  DOCUMENTS {
    integer id PK
    text tenant_id
    text title
    text version
    date valid_from
    date valid_to
    text status
    text filename
    text created_at
  }
  CHUNKS {
    integer id PK
    integer document_id FK
    integer chunk_index
    text strategy
    text content
    text embedding_json
  }
  QUERY_LOGS {
    integer id PK
    text tenant_id
    text question
    text document_ids_json
    text retrieved_chunk_ids_json
    text status
    text answer
    text created_at
  }
  SETTINGS {
    text key PK
    text value
  }
  AGENT_RUNS ||--o{ TRACE_STEPS : has
  AGENT_RUNS {
    text id PK
    text username
    text tenant_id
    text route
    text status
    text reason
    text model
    text prompt_version
    integer message_length
    text proposal
    text source_chunk_ids
    text created_at
    text finished_at
  }
  TRACE_STEPS {
    text run_id PK
    integer step PK
    text type
    text name
    real latency_ms
    integer input_tokens
    integer output_tokens
    integer tokens_estimated
    real cost
    text chunk_ids
    text error
    text summary
  }
  USERS ||--o{ SESSIONS : has
  USERS {
    text username PK
    text tenant_id
    text role
  }
  SESSIONS {
    text token_hash PK
    text username FK
    real created_at
    real expires_at
  }
```

`documents` is unique on `(tenant_id, title, version)`; validity dates are inclusive. When you upload a new version with the same tenant and title that starts later and overlaps an existing validity period, the system shortens the old version's `valid_to` to the day before the new version's `valid_from`, in the same transaction. A new version that starts before or on the same day as the version it overlaps is rejected; non-overlapping periods can be uploaded in any order. Deleting a document cascades to its chunks. `query_logs` stores question and answer data: use only non-sensitive data in the demo.

## Running the app

1. Install Python 3.10+ and make sure you have Internet access to install the libraries and download the embedding model the first time. Ollama is not required. The embedding model is downloaded automatically to `.cache/models` on the first upload or search.

2. In the repo directory, create the configuration file from the template and fill in the provider's base URL and API key in `.env`:

   ```sh
   cp .env.example .env
   ```

   The agent also needs a model that supports tool calling. After filling in `.env` and installing the dependencies below, check it with `.venv/bin/python scripts/check_tool_calling.py`, which sends one small request.

   Set `LLM_BASE_URL` to the provider's base URL (for example `https://host/v1`, without `/chat/completions`), `LLM_API_KEY` to the key and `LLM_MODEL=qwen-3.7-flash`. The app calls `POST {LLM_BASE_URL}/chat/completions` with a Bearer token and requests `response_format: {"type":"json_object"}`; the provider/model must support JSON mode. Check the exact base URL and model ID with your provider. If you previously created a `.env` with `DEEPSEEK_*` variables, replace them with the new `LLM_*` variables.

   The old `OLLAMA_URL` and `EMBED_MODEL` variables are no longer used; you do not have to delete them to run the app. The `.env` file is loaded automatically when the backend starts and is already listed in `.gitignore`. The old `SCORE_THRESHOLD` variable is no longer used; set `RETRIEVAL_MIN_SCORE` to adjust the new threshold. Do not share the API key or commit this file. Then install the dependencies into `.venv` and start the server (`make run` is `uvicorn src.main:app` on `127.0.0.1:8000`; use `make run PORT=8001` for another port):

   ```sh
   make setup
   make run
   ```

3. In another terminal, load the 5 sample documents once (the script logs in as alice and carol):

   ```sh
   make seed
   ```

   Or upload them manually from the UI following `sample_docs/manifest.json`. Running the seed script a second time on the same database reports a duplicate version; to start over, stop the server and delete `data.db` (the demo data will be lost).
4. Open `http://127.0.0.1:8000`, choose **alice** as the demo user and ask `How many days can I work from home?` or `Please open a ticket: the VPN disconnects every hour`. You can also try the API at `http://127.0.0.1:8000/docs`: run `POST /api/login` first and the browser sends the cookie with later requests.

Configure `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `DATABASE_PATH`, `LOCAL_EMBED_MODEL`, `RETRIEVAL_MIN_SCORE`, `CHUNK_THRESHOLD`, `SESSION_TTL_HOURS`, `SESSION_COOKIE_SECURE` and the agent and price settings in `.env` or as environment variables. Environment variables that are already set take precedence. The service returns 503 if the key is missing or the embedding model is unavailable, and 502 if the LLM API returns an error. `/api/ask` calls the LLM only if the highest chunk score reaches the threshold; it then sends the whole top 3 so the LLM can find evidence, and declines to answer if there is not enough information. `/api/search` does not call the chat API. Scanned PDFs without a text layer need OCR, which is out of scope.

### API examples

```sh
# Log in as alice and keep the session cookie in a file.
curl -c cookies.txt -X POST http://127.0.0.1:8000/api/login \
  -H 'Content-Type: application/json' -d '{"username":"alice"}'

curl -b cookies.txt http://127.0.0.1:8000/api/documents

curl -b cookies.txt -X POST http://127.0.0.1:8000/api/search \
  -H 'Content-Type: application/json' \
  -d '{"question":"How many days can I work from home?","document_ids":[1,2,3,4],"top_k":3,"strategy":"semantic"}'
```

```sh
# Start a run. The response contains its ID.
curl -b cookies.txt -X POST http://127.0.0.1:8000/api/agent/runs \
  -H 'Content-Type: application/json' \
  -d '{"message":"Please open a ticket: the VPN disconnects every hour"}'

# Read the run and its trace.
curl -b cookies.txt http://127.0.0.1:8000/api/agent/runs/RUN_ID
curl -b cookies.txt http://127.0.0.1:8000/api/agent/runs/RUN_ID/trace
```

Replace the IDs in the example with IDs from `GET /api/documents`. Change `strategy` to `structure` to compare the chunk lists and scores. `/api/ask` accepts `question` and `document_ids`, and returns `status`, `answer`, `citations` and `chunks`. IDs that do not belong to the tenant or are no longer valid do not appear in the results; an empty selection is rejected.

## Test results and diagnosis

| Assignment case | How to reproduce | Result |
|---|---|---|
| TC1 question answered by RAG only | `.venv/bin/python -m pytest tests/test_tc1_rag_only.py` | Pass with a fake model and in two runs with `deepseek-flash` |
| TC12 trace without sensitive data | `.venv/bin/python -m pytest tests/test_tc12_trace.py` | Pass with a fake model; real runs with `deepseek-flash` show latency and provider-reported tokens for each step |

The remaining assignment cases are not implemented yet. In a small check with `deepseek-flash` on 2026-12-29, 9 of 9 clear ticket requests produced a proposal; other models have not been tested.

Run `make test`: **175 passed**. No API key, `.env` file or model download is needed. The integration tests use a temporary SQLite database, the FastAPI TestClient and deterministic fake embeddings/chat; they do not verify the quality of the real models or the UI in a browser. The retrieval cases below are numbered separately from the assignment cases; login and access rules are covered by [test_session_identity.py](tests/test_session_identity.py) and [test_document_access.py](tests/test_document_access.py).

| Retrieval case | Result / limits |
|---|---|
| R1 | Pass with fake models: the question "work from home" retrieves the "Remote work" chunk; the fake chat returns 3 days and a citation. The paraphrasing ability of the local embedding model and the real chat model has not been confirmed. |
| R2 | With fake embeddings, remote current has cosine **1.0** and annual leave **0.0**; only two chunks are eligible in this fixture, so there is no third top-3 result. The fake mapping deliberately puts `home` and `remote` in the same vector; this is not evidence about the real semantic model. Use the `/api/search` example after seeding to record real top-3 scores. |
| R3 | Pass with fake models: the cafeteria question has an orthogonal vector, scores below the threshold and returns `not enough information`. For an off-topic question with high similarity, the chat model still has to recognise that information is missing. |
| R4 | Pass: the old version's `valid_to` is shortened to 2024-12-31 and it is not retrieved at test time; the new version is used. |
| R5 | Pass: the Northstar chunk does not enter Acme retrieval, even when its ID is sent; the debug/delete endpoints cannot access it either. |
| R6 | Pass: when only Annual Leave is selected there is no Remote Work chunk, and the work-from-home question is declined with fake vectors. |
| R7 | Pass for the mechanical check: when the highest score passes the threshold, citation IDs must belong to the retrieved chunks; a fake ID is rejected with a 502 error; an ID such as `chunk:13` is normalised and checked against the retrieved chunks. Whether a chunk supports each claim is not proven automatically: that needs manual comparison or an entailment evaluation. |
| R8 | Worked example: for "Does Acme allow five remote days?", the Northstar passage "five remote days" may be the most similar to the question but belongs to the wrong tenant. The filter removes it before top-k. Even within one tenant, a passage saying "five days are prohibited" may be more similar to the question than the passage with the right answer: similarity does not fully understand negation or validity. Real scores have not been measured. |

To tell failures apart, look at `/api/search` or the chunk list. If the right chunk is not in the top-k, the problem is in ingestion/chunking/filtering/embedding/retrieval; if the right chunk is there but the answer is wrong or the citation does not support it, the problem is in generation/grounding. Try both `strategy` values, record the question and the top 3 chunks/scores, and check each claim against its source.

## Demo limits

The login has no password, so it is not real authentication; run the app only on `127.0.0.1`. Do not deploy publicly with real data before replacing the demo login with real authentication such as SSO, enabling HTTPS with `SESSION_COOKIE_SECURE=true`, and adding prompt injection protection and log controls. `query_logs` still stores the full question text of `/api/ask`, and a proposed ticket can repeat what the user typed, so use fake data only. The system checks that a citation points to a retrieved chunk but does not guarantee that the source actually proves every claim; users must compare the content themselves. Validity dates use the server's local date. Embedding and LLM API requests are synchronous and can take time, and large files need a dedicated background/indexing solution.
