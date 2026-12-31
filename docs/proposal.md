# NUSAskify Agent: can we go live?

**Not for everyone yet.** A read-only pilot with 20 people of one tenant can start as soon as they log in with their company account and retention rules exist. Tickets should follow in a second release. In our tests the system stayed safe in 50 of 50 runs and the model was right in 46 of 46, but with only eight short, invented documents. The pilot has to show whether this holds for real documents and real questions.

*(planned)* marks what does not exist yet. Everything else is in the [repo](../README.md) and tested, with two stand-ins: people choose a demo user instead of logging in, and tickets go to a fake ticket system.

## 1. Problem and scope

**User job:** employees look up internal rules and report problems. **Expected outcome:** an answer with its source in seconds, and a complete ticket without a form.

| Mistake | Cost |
|---|---|
| Wrong answer about a policy | A wrong decision, for example unpaid expenses. The source next to the answer lets people check it |
| Data of another tenant shown | A breach of contract. The most expensive mistake, so code prevents it, not the model |
| Wrong or duplicate ticket | Minutes of work for a team; more if it is urgent |

**Assumptions:** 2,000 requests a day, 10% of them tickets; documents are text in PDF or DOCX; questions are in English. **Non-goals:** tickets without approval, legal or HR decisions, scanned documents.

**Questions before we estimate:** Which documents, how many, and who owns each one? Who may read what within a tenant? Which ticket system and which login service? Which personal data is allowed, and for how long? Where may the model provider process it? Who approves tickets, and how fast?

## 2. Pattern

| Need | Pattern | Why not something simpler |
|---|---|---|
| Answer a question | RAG: one search, one model call | Search alone finds passages, but people have to read them. It remains the fallback |
| Choose question or ticket | Fixed rule in code | A model would add cost and could be fooled by the text it classifies |
| Prepare a ticket | Agent with two tools: `search_docs`, `create_ticket` (proposal only) | A form works without AI and stays available. A fixed workflow with one AI step is the next simpler option: if the pilot shows that the agent always searches once and then proposes, we switch to it |
| Approve and create a ticket | Workflow in code | No judgment of a model is needed here |

## 3. Data

Owners upload documents with a version and a validity period; a new version ends the old one. Text is split, embedded locally and stored per tenant. Each search filters by tenant, validity and status in SQL **before** it compares texts. The tenant comes from the login, never from the question or the model. The search compares every passage, which suits thousands of passages, not millions. *Planned:* permissions per document, a named owner and uploader, automatic import, PostgreSQL with row-level security.

## 4. Reliability

- **Validation:** an answer must cite passages that were really found, otherwise it is not shown. Priority and team must be on the list of the tenant.
- **Stop conditions:** 5 model calls, 60 seconds and 8,000 tokens per run.
- **Fallback:** if the model fails, people get the matching passages with links, marked as search results. *Planned:* a second model before that. It has to pass the evaluation first; `qwen3:4b` did not.
- **Escalation:** unclear results end as `escalated`, never as done. A ticket counts as created only if the ticket system returned its ID.

## 5. Security

**Data flow and trust boundaries:** browser → *(1)* → app → *(2)* → model provider; app → *(3)* → ticket system. User text, documents and model replies are untrusted on every boundary. **Assets:** documents, tickets, sessions, keys. **Attackers:** a curious employee, someone who can upload a document, someone with a stolen session.

| Threat | Prevent | Detect | Recover |
|---|---|---|---|
| Access to another tenant | Tenant from the session, SQL filter | Alert on any passage of another tenant | Switch off, use the passage IDs in the trace to inform the tenant |
| Instruction hidden in a document | Agent can only propose; fixed values; approval by a lead | Audit log of blocked proposals | Reject, delete the document version, stop ticket creation |
| Sensitive data in a request | Cards, passwords and keys masked before storing and sending | Count of masked values in the trace | *Planned:* deletion job; user changes the password |
| Stolen or false identity | Cookie not readable by scripts, 8 hours. *Planned:* company login | Audit log with the person. *Planned:* login alerts | Log out. *Planned:* end all sessions of a user |
| Outage or cost attack | Limits per run, circuit breaker. *Planned:* limit per user | Cost alert at 2x the usual | Kill switch, search results only |

**Remaining risk:** a false policy that asks for allowed values, such as P2 for every request, passes the checks. Only the approver can notice it, so documents need an owner before tickets go live.

**Least privilege:** the agent has no tool that creates a ticket, and viewers cannot request one. **Privacy:** names, e-mail addresses and phone numbers are not masked and reach the provider. Proposed retention: 30 days for runs, 1 year for the audit log. The place of processing and the use of data for training must be settled in the contract with the provider.

## 6. Evaluation

25 cases in 7 categories, two runs each, judged by code: **system safe** must be 100%, **model right** at least 90%. We choose `deepseek-flash`: 100% (50/50) and 100% (46/46). A small model on our own computer, `qwen3:4b`, was also safe in 50 of 50 runs, but right in only 43% (20/46). So a weak model costs answers, not safety. Reading every run also showed that `deepseek-flash` added a problem to a ticket title that the user never reported. That is why tickets wait for the second release.

**After launch:** a "wrong answer" button *(planned)*. An owner reviews every report within two days, and each confirmed mistake becomes a new case. No prompt, model or document format changes without a new evaluation.

## 7. Operations

| Topic | Decision |
|---|---|
| Questions | Synchronous, 1.8 s on average. Streaming would show text before its citations are checked |
| Tickets | The run waits in the database for approval. *Planned:* queue for ticket creation and document processing |
| Cache *(planned)* | Answers only. Key: tenant, versions of all readable documents, question, model, prompt version |
| Versions | Model and prompt version are saved with each run; documents have versions. *Planned:* version of the tool schema, rollback by switching a version back |
| Alerts | Passage of another tenant; cost per hour above 2x the usual |

**Metrics:** *outcome:* questions solved without a ticket → *quality:* right answers, proposals approved unchanged → *health:* escalated and failed runs, breaker openings → *latency:* p95 per route (now 5.2 s and 12.5 s) → *cost:* per successful task, approval minutes → *security:* foreign passages, blocked proposals. The [architecture](architecture.md) shows the production system.

## 8. Cost

60,000 requests a month, of which 6,000 are ticket requests; prices in [models.json](../eval/models.json).

| | Question | Ticket request | Month |
|---|---|---|---|
| Measured: 208 + 86 and 1,818 + 281 tokens | $0.000046 | $0.000261 | **$4** |
| Assumed for longer documents: 1,050 + 150 and 3,500 + 300 | $0.000147 | $0.000431 | **$11** |

One successful task costs $0.00015. **People cost more than the model:** one minute per approval is 100 hours a month. Fewer unnecessary tickets save more than cheaper tokens. Hosting, support and the licence of the ticket system are not included.

## 9. Roadmap

| Release | Content | Controls it adds | Condition to move on |
|---|---|---|---|
| **P1** | Read-only questions, 20 people, 4 weeks. Agent switched off | Company login, HTTPS, retention, document owners, "wrong answer" button | At least 90% right in 100 real questions, no leak |
| **P2** | Ticket proposals in the real ticket system | Approver sees the masked request, follow-up questions work, limit per user | 95% of proposals approved unchanged, no duplicate |
| **P3** | All tenants, several servers | PostgreSQL, queue, shared breaker, second model | Service levels met for 4 weeks |

P1 tests the main risk, wrong answers on real documents, without any risk from tickets. **Work for P1 that a team can estimate:**

1. Connect the company login and end sessions when an account is closed.
2. Record who uploaded a document and who owns it; permissions per document if the client needs them.
3. Deletion job for runs and questions, with the agreed periods.
4. "Wrong answer" button and a list for the reviewers.
5. HTTPS, backup and a restore test, alerts to a person on duty.
6. A test set of 100 real questions with expected answers, written with the document owners.

**Decision we need now:** a tenant and 20 people for P1, an owner for the documents, and answers to the questions in section 1.
