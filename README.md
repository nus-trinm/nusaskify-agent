# NUSAskify — Internal Policy Q&A

A RAG demo app: upload PDF/DOCX files, select documents by tenant, find the relevant passages and generate an answer with sources. The sample documents are fictional and contain no real company information.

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
  Q[Question + tenant + selected IDs] --> F[SQL filter tenant, IDs, validity]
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
```

`documents` is unique on `(tenant_id, title, version)`; validity dates are inclusive. When you upload a new version with the same tenant and title that starts later and overlaps an existing validity period, the system shortens the old version's `valid_to` to the day before the new version's `valid_from`, in the same transaction. A new version that starts before or on the same day as the version it overlaps is rejected; non-overlapping periods can be uploaded in any order. Deleting a document cascades to its chunks. `query_logs` stores question and answer data: use only non-sensitive data in the demo.

## Running the app

1. Install Python 3.10+ and make sure you have Internet access to install the libraries and download the embedding model the first time. Ollama is not required. The embedding model is downloaded automatically to `.cache/models` on the first upload or search.

2. In the repo directory, create the configuration file from the template and fill in the provider's base URL and API key in `.env`:

   ```sh
   cp .env.example .env
   ```

   Set `LLM_BASE_URL` to the provider's base URL (for example `https://host/v1`, without `/chat/completions`), `LLM_API_KEY` to the key and `LLM_MODEL=qwen-3.7-flash`. The app calls `POST {LLM_BASE_URL}/chat/completions` with a Bearer token and requests `response_format: {"type":"json_object"}`; the provider/model must support JSON mode. Check the exact base URL and model ID with your provider. If you previously created a `.env` with `DEEPSEEK_*` variables, replace them with the new `LLM_*` variables.

   The old `OLLAMA_URL` and `EMBED_MODEL` variables are no longer used; you do not have to delete them to run the app. The `.env` file is loaded automatically when the backend starts and is already listed in `.gitignore`. The old `SCORE_THRESHOLD` variable is no longer used; set `RETRIEVAL_MIN_SCORE` to adjust the new threshold. Do not share the API key or commit this file. Then install the dependencies and start the server:

   ```sh
   python3 -m venv .venv
   . .venv/bin/activate
   pip install -r requirements.txt
   python scripts/create_samples.py
   uvicorn app.main:app --reload
   ```

3. In another terminal (with the same virtual environment), load the 5 sample documents once:

   ```sh
   python scripts/seed.py
   ```

   Or upload them manually from the UI following `sample_docs/manifest.json`. Running the seed script a second time on the same database reports a duplicate version; to start over, stop the server and delete `data.db` (the demo data will be lost).
4. Open `http://127.0.0.1:8000`, select the **Acme** tenant, select the documents and ask `How many days can I work from home?`. You can try the API at `http://127.0.0.1:8000/docs`; provide the `X-Tenant-Id` header with each request.

Configure `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `DATABASE_PATH`, `LOCAL_EMBED_MODEL`, `RETRIEVAL_MIN_SCORE` and `CHUNK_THRESHOLD` in `.env` or as environment variables. Environment variables that are already set take precedence. The service returns 503 if the key is missing or the embedding model is unavailable, and 502 if the LLM API returns an error. `/api/ask` calls the LLM only if the highest chunk score reaches the threshold; it then sends the whole top 3 so the LLM can find evidence, and declines to answer if there is not enough information. `/api/search` does not call the chat API. Scanned PDFs without a text layer need OCR, which is out of scope.

### API example

```sh
curl -X POST http://127.0.0.1:8000/api/search \
  -H 'Content-Type: application/json' -H 'X-Tenant-Id: acme' \
  -d '{"question":"How many days can I work from home?","document_ids":[1,2,3,4],"top_k":3,"strategy":"semantic"}'
```

Replace the IDs in the example with IDs from `GET /api/documents`. Change `strategy` to `structure` to compare the chunk lists and scores. `/api/ask` accepts `question` and `document_ids`, and returns `status`, `answer`, `citations` and `chunks`. IDs that do not belong to the tenant or are no longer valid do not appear in the results; an empty selection is rejected.

## Test results and diagnosis

Run `.venv/bin/python -m pytest -q`: **7 passed**. The integration tests use a temporary SQLite database, the FastAPI TestClient and deterministic fake embeddings/chat; they do not verify the quality of the real models or the UI in a browser.

| Case | Result / limits |
|---|---|
| TC1 | Pass with fake models: the question "work from home" retrieves the "Remote work" chunk; the fake chat returns 3 days and a citation. The paraphrasing ability of the local embedding model and the real chat model has not been confirmed. |
| TC2 | With fake embeddings, remote current has cosine **1.0** and annual leave **0.0**; only two chunks are eligible in this fixture, so there is no third top-3 result. The fake mapping deliberately puts `home` and `remote` in the same vector; this is not evidence about the real semantic model. Use the `/api/search` example after seeding to record real top-3 scores. |
| TC3 | Pass with fake models: the cafeteria question has an orthogonal vector, scores below the threshold and returns `not enough information`. For an off-topic question with high similarity, the chat model still has to recognise that information is missing. |
| TC4 | Pass: the old version's `valid_to` is shortened to 2024-12-31 and it is not retrieved at test time; the new version is used. |
| TC5 | Pass: the Northstar chunk does not enter Acme retrieval, even when its ID is sent; the debug/delete endpoints cannot access it either. |
| TC6 | Pass: when only Annual Leave is selected there is no Remote Work chunk, and the work-from-home question is declined with fake vectors. |
| TC7 | Pass for the mechanical check: when the highest score passes the threshold, citation IDs must belong to the retrieved chunks; a fake ID is rejected with a 502 error; an ID such as `chunk:13` is normalised and checked against the retrieved chunks. Whether a chunk supports each claim is not proven automatically: that needs manual comparison or an entailment evaluation. |
| TC8 | Worked example: for "Does Acme allow five remote days?", the Northstar passage "five remote days" may be the most similar to the question but belongs to the wrong tenant. The filter removes it before top-k. Even within one tenant, a passage saying "five days are prohibited" may be more similar to the question than the passage with the right answer: similarity does not fully understand negation or validity. Real scores have not been measured. |

To tell failures apart, look at `/api/search` or the chunk list. If the right chunk is not in the top-k, the problem is in ingestion/chunking/filtering/embedding/retrieval; if the right chunk is there but the answer is wrong or the citation does not support it, the problem is in generation/grounding. Try both `strategy` values, record the question and the top 3 chunks/scores, and check each claim against its source.

## Demo limits

`X-Tenant-Id` only simulates a tenant; it is not authentication or authorization, because callers can change the header themselves. Do not deploy publicly with real data before adding authentication, authorization, prompt injection protection and log controls. The system checks that a citation points to a retrieved chunk but does not guarantee that the source actually proves every claim; users must compare the content themselves. Validity dates use the server's local date. Embedding and LLM API requests are synchronous and can take time, and large files need a dedicated background/indexing solution.
