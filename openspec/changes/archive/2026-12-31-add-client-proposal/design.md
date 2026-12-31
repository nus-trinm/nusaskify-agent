# Design

## Context

For the motivation, see proposal.md, Why. The assignment lists nine topics for the proposal document and the parts that the diagram has to mark. Steps 1 to 6 provide the facts. The app is a demo: login without a password, one SQLite file, one server process.

## Goals / Non-Goals

**Goals:**

- The positions below are agreed before the document is written.
- Every claim links to a test, a result or a file.

**Non-Goals:**

- Building the missing production parts.
- Fixing the two findings of the evaluation. They become conditions in the roadmap.
- Slides or a translated version.

## Decisions

### 1. The answer to the client

**"Not for everyone yet. A read-only pilot can start once people log in with their company account."**

| | Reason |
|---|---|
| Ready | Questions with sources, tenant isolation, masking, search results when the model fails, a switch that turns the agent off |
| Not ready | No real login, no retention rules, tested with eight short documents only |
| Tickets later | The model invented a detail in a ticket title, and the approver cannot see the original request |

- *"Yes, go live":* the tests pass, but they say nothing about real documents or real users.
- *"No":* would hide that the main risk, wrong or leaked answers, can be tested cheaply now.

### 2. Roadmap

| Release | Content | Added controls | Condition to move on |
|---|---|---|---|
| P1 | Read-only questions for 20 pilot users of one tenant, 4 weeks. Agent off | Company login, HTTPS, retention, named owner per document | At least 90% right on 100 real questions, no leak, every wrong answer reviewed |
| P2 | Ticket proposals with approval in the real ticket system | Approver sees the masked request, follow-up questions work, limit per user | At least 95% of proposals approved unchanged, no duplicate, no unconfirmed ticket left open |
| P3 | All tenants, several servers | PostgreSQL with row-level security, queue, shared breaker, second model as fallback | Service levels met for 4 weeks |

Tickets without approval are not planned. The evaluation gives no reason to trust the model that far.

### 3. Monthly cost

Assumptions: 2,000 requests a day, 30 days, 10% ticket requests, one model at full input price.

| Scenario | Per question | Per ticket request | Per month |
|---|---|---|---|
| Measured with the short sample documents | $0.000046 | $0.000261 | about $4 |
| Assumed longer documents (1,050 and 3,500 input tokens) | $0.000147 | $0.000431 | about $11 |

**The model is not the main cost.** 6,000 tickets a month at one minute each are 100 hours of approval work. The proposal says so, because it changes what the client should optimize: fewer unnecessary tickets, not cheaper tokens. Hosting and support are listed as open, not guessed.

### 4. Production architecture

One Mermaid diagram with solid lines for what exists and dashed lines for what is planned.

| Topic | Position |
|---|---|
| Questions | Synchronous. Streaming only if the pilot shows that people wait too long; citations have to be checked before text is shown |
| Ticket creation, document processing | Queue with the run ID or document version as key, so a retry never creates a second one |
| Approval | Asynchronous; the run waits in the database, as today |
| Cache | Answers only. The key contains tenant, IDs and versions of all documents the user may read, normalized question, model and prompt version. A new document version or a changed permission therefore never hits an old entry |
| Fallback | Second model, then search results with links, then a clear error |
| Versions | Prompt, model, tool schema and documents each have a version, saved with every run. Rollback means switching the version back |

### 5. Evidence

| File | Content | Model |
|---|---|---|
| `sample-trace.json` | Ticket request, approval, ticket ID | `deepseek-flash` |
| Screenshots | Answer with sources, waiting approval, blocked viewer, masked data, model down, ticket system down, agent off | `deepseek-flash` for the first two, demo flags or no model for the others |
| `test-cases.txt` | Output of the tests for TC1 to TC12 | Fake model |

`scripts/export_trace.py` reads a run through the API like any user, so it can only export what that user may see. Each image caption says which model was used.

### 6. README

Order: what it is, results table, setup and demo commands, proposal and architecture, evaluation, attack table, then the details per topic. The cases R1 to R8, chunking, data model and flow of the search move to `docs/retrieval.md` without changes.

### 7. End of the project

`docs/next-steps.md` is deleted only when TC11 is complete, because it describes how to finish it. The reviewer's contact data is not written into the repo.

## Risks / Trade-offs

- [Three pages for nine topics are tight] → Tables instead of text, details linked to the README. The page count is checked with a real print.
- [The second model may not arrive in time] → TC11 is reported as partly done with the reason. Everything else is complete.
- [Screenshots become outdated] → Only cases that no longer change; the commands are next to them.
- [The price comes from a price list that may change] → Date and source are in `eval/models.json`.

## Migration Plan

Documentation only. To roll back, revert the branch.
