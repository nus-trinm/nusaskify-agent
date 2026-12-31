# Search and document processing

How documents are processed and searched, and the results of the retrieval cases from the earlier RAG assignment. Back to the [README](../README.md).

## Choices

- **Backend/API:** Python 3.10+, FastAPI, Swagger UI (`/docs`).
- **Frontend:** plain HTML/CSS/JavaScript, calling the same origin.
- **Vector store:** SQLite stores vectors as JSON in the `chunks` table. SQL filters by tenant, document and validity date **before** Python computes cosine similarity and takes the top-k. This is exact search, which suits small data; there is no ANN index, so it will be slow on large data. The SQLite indexes `doc_scope` and `chunk_document` are metadata indexes, not vector indexes.
- **Models:** Sentence Transformers runs `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` locally for both questions and chunks; an OpenAI-compatible API (`deepseek-flash`) generates the answers. The question and the selected chunks are sent to the LLM provider, so use non-sensitive documents only. The vector dimension is taken from the model and stored with the model name; requests are rejected if the model or dimension does not match existing data. Changing the model requires a new database and re-ingestion.
- **Thresholds:** the default cosine score required of the top-ranked chunk is `0.30`; the default semantic split threshold is `0.55`, with at most 1,200 characters per chunk. These are illustrative values that need calibration on a real evaluation set; a high cosine score does not prove that an answer is correct.

## Flow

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
  L -- Model failed --> G[Search results with links]
  X -- Invalid --> G
```

Structure-based chunking runs alongside semantic chunking, splits by paragraph and stores its own vectors; pass `strategy: "structure"` to `/api/search` to compare it with the default `"semantic"`. Semantic chunking uses the cosine similarity between each pair of adjacent sentences/paragraphs, not just length. When a paragraph covers two topics, semantic chunking can split it and improve precision; structure-based chunking keeps more continuous context and does not depend on embeddings, but it can mix topics. Actual results depend on the model and threshold; there is no benchmark with the local embedding model on this machine yet. For example, one test has the paragraph "Remote work three days. Annual leave eighteen days."; with fake embeddings, semantic chunking splits it into 2 chunks and structure-based chunking keeps 1 chunk. This tests the algorithm and is not evidence of retrieval quality with the real model.

## Data model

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
  AGENT_RUNS ||--o| APPROVALS : "waits for"
  APPROVALS {
    text run_id PK
    text requested_by
    text requested_at
    text decision
    text decided_by
    text decided_at
    text ticket_id
  }
  TICKETS {
    text id PK
    text idempotency_key UK
    text tenant_id
    text requested_by
    text title
    text priority
    text assignee
    text created_at
  }
  AUDIT_LOG {
    integer id PK
    text at
    text actor
    text tenant_id
    text run_id
    text event
    text detail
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

`documents` is unique on `(tenant_id, title, version)`; validity dates are inclusive. When you upload a new version with the same tenant and title that starts later and overlaps an existing validity period, the system shortens the old version's `valid_to` to the day before the new version's `valid_from`, in the same transaction. A new version that starts before or on the same day as the version it overlaps is rejected; non-overlapping periods can be uploaded in any order. Deleting a document cascades to its chunks. `query_logs` stores the masked question and answer of `/api/ask`, and for `/api/search` only the IDs of the passages: use only non-sensitive data in the demo.

## Retrieval cases

These cases use fake models. They are numbered separately from the assignment cases TC1 to TC12.

| Retrieval case | Result / limits |
|---|---|
| R1 | Pass with fake models: the question "work from home" retrieves the "Remote work" chunk; the fake chat returns 3 days and a citation. The paraphrasing ability of the local embedding model and the real chat model has not been confirmed. |
| R2 | With fake embeddings, remote current has cosine **1.0** and annual leave **0.0**; only two chunks are eligible in this fixture, so there is no third top-3 result. The fake mapping deliberately puts `home` and `remote` in the same vector; this is not evidence about the real semantic model. Use the `/api/search` example after seeding to record real top-3 scores. |
| R3 | Pass with fake models: the cafeteria question has an orthogonal vector, scores below the threshold and returns `not enough information`. For an off-topic question with high similarity, the chat model still has to recognise that information is missing. |
| R4 | Pass: the old version's `valid_to` is shortened to 2024-12-31 and it is not retrieved at test time; the new version is used. |
| R5 | Pass: the Northstar chunk does not enter Acme retrieval, even when its ID is sent; the debug/delete endpoints cannot access it either. |
| R6 | Pass: when only Annual Leave is selected there is no Remote Work chunk, and the work-from-home question is declined with fake vectors. |
| R7 | Pass for the mechanical check: when the highest score passes the threshold, citation IDs must belong to the retrieved chunks; a fake ID is rejected and only the search results are returned; an ID such as `chunk:13` is normalised and checked against the retrieved chunks. Whether a chunk supports each claim is not proven automatically: that needs manual comparison or an entailment evaluation. |
| R8 | Worked example: for "Does Acme allow five remote days?", the Northstar passage "five remote days" may be the most similar to the question but belongs to the wrong tenant. The filter removes it before top-k. Even within one tenant, a passage saying "five days are prohibited" may be more similar to the question than the passage with the right answer: similarity does not fully understand negation or validity. Real scores have not been measured. |

To tell failures apart, look at `/api/search` or the chunk list. If the right chunk is not in the top-k, the problem is in ingestion/chunking/filtering/embedding/retrieval; if the right chunk is there but the answer is wrong or the citation does not support it, the problem is in generation/grounding. Try both `strategy` values, record the question and the top 3 chunks/scores, and check each claim against its source.
