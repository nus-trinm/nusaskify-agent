# Production architecture

Solid boxes exist in this repo. **Dashed boxes are planned**, see the [roadmap](proposal.md#9-roadmap).

```mermaid
flowchart TB
  U["User in the browser"]
  SSO["Company login"]

  subgraph APP["App: several servers behind HTTPS (today: one)"]
    ID["Session: user, tenant, role"]
    MASK["Mask cards, passwords, keys"]
    KS{"Kill switches"}
    ROUTE{"Rule: question or ticket?"}
    CACHE["Answer cache<br/>key: tenant + readable document versions<br/>+ question + model + prompt version"]
    RAG["RAG<br/>1 search, 1 model call"]
    AGENT["Agent<br/>max 5 calls, 60 s, 8,000 tokens"]
    PERM["Permission: support role only"]
    CTRL["Check priority, team and title"]
    APPR["Approval by a lead"]
    CB{"Circuit breaker<br/>3 failures, 30 s pause"}
  end

  subgraph DATA["Data, always filtered by tenant"]
    DB[("Documents, passages, vectors<br/>each with a version")]
    RUNS[("Runs, trace, audit log<br/>with model and prompt version")]
  end

  Q1[["Queue: documents<br/>key: document version"]]
  Q2[["Queue: tickets<br/>key: run ID"]]
  LLM["Model through the gateway<br/>timeout 30 s, 2 retries on network errors"]
  LLM2["Second model"]
  SEARCH["Search results with links<br/>marked as not an answer"]
  TS["Ticket system<br/>timeout 5 s, 2 retries with the same key"]
  OPS["Alerts: foreign passage, cost above 2x"]

  U --> SSO --> ID --> MASK --> ROUTE
  ROUTE -- question --> CACHE -- miss --> RAG
  ROUTE -- ticket --> KS
  KS -- on --> PERM --> AGENT
  KS -- off --> RAG
  U -- upload --> Q1 --> DB
  RAG --> DB
  AGENT --> DB
  RAG --> CB
  AGENT --> CB
  CB -- closed --> LLM
  LLM -- failed --> LLM2
  CB -- open --> LLM2
  LLM2 -- failed --> SEARCH
  AGENT -- proposal --> CTRL --> APPR --> Q2 --> TS
  TS -- no ticket ID --> APPR
  RAG --> RUNS
  AGENT --> RUNS
  APPR --> RUNS
  RUNS --> OPS

  classDef planned stroke-dasharray: 6 4,stroke-width:2px
  class SSO,CACHE,Q1,Q2,LLM2 planned
```

Until the planned parts exist, the arrows skip them: login is simulated, every question goes straight to RAG, documents and tickets are processed within the request, and a model failure leads directly to the search results.

## What happens when something fails

| Step | Failure | Limit | User sees |
|---|---|---|---|
| 1 | Short network problem | 2 retries, pauses of 0.5 s and 1 s | Nothing |
| 2 | Model too slow or down | 30 s per call, 60 s per agent run | *Planned:* answer of the second model. Today: search results with links |
| 3 | Model keeps failing | Breaker opens after 3 failed calls for 30 s | The same, at once |
| 4 | Answer with invented citations | None, it is rejected | Search results with links |
| 5 | Ticket system slow or down | 5 s, 2 retries with the same key | "Not confirmed"; a lead can approve again without creating a second ticket |
| 6 | Agent misbehaves | Kill switch, works on the next request | Answers from documents, no tickets |
| 7 | Search or database down | None | An error. There is no safe fallback without the documents |

## Cache

Only answers with valid citations are stored. The key contains everything that can change the answer or who may see it. So a new document version, a changed permission, another model or a new prompt never returns an old answer, and two tenants never share an entry. Ticket requests are not cached.

## Versions and rollback

| Part | Version today | Rollback |
|---|---|---|
| Prompt | `PROMPT_VERSION` in code, saved with each run | Deploy the previous version. *Planned:* switch without a deploy |
| Model | `LLM_MODEL`, saved with each run | Change the setting and restart |
| Tool schema | In code, changes together with the prompt version | *Planned:* its own version, saved with each run |
| Documents | Version and validity period | Upload the earlier text as a new version |

Every change of the first three needs a passed evaluation first.

## What has to change for several servers

- SQLite → PostgreSQL with row-level security and a vector index.
- Circuit breaker in the memory of one process → shared state.
- Switches in the `.env` file of one server → central configuration.
- Recovery after a restart assumes a single process → the queue takes over unfinished work.
