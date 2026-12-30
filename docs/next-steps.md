# Next steps

Working notes for finishing the project, updated on 2026-12-30 during step 6. Step 6 waits for a second model and prices; step 7 has not been started. Delete this file before the final submission.

Items marked **Decide** need an answer in the proposal of that step. Everything called "suggested" is a starting point, not an agreed design.

## 1. Where things stand

| Step | Content | Test cases | State |
|---|---|---|---|
| 0–1 | Repo, module split, session identity | | Merged |
| 2 | Agent loop, routing, tracing | TC1, TC12 | Merged |
| 3 | Ticket controls, approval, audit log | TC2, TC3, TC4 | Merged |
| 4 | Attacks and masking | TC5, TC6, TC7, TC8 | Merged |
| 5 | Failure handling | TC9, TC10 | Merged |
| **6** | **Evaluation and alerts** | **TC11** | **Coded on `step-6-evaluation`; second model and prices missing** |
| 7 | Proposal, architecture, evidence, final README | | Open |

`step-6-evaluation` passes 580 tests. The OpenSpec change `add-evaluation` is active; finished ones are in `openspec/changes/archive/`.

## 2. Start here

```sh
git switch main && git status
git push origin main        # if "git status" says that main is ahead
make test                   # expect 580 passed
git switch -c step-7-proposal
openspec new change add-client-proposal
```

Every step so far followed the same order:

1. New branch from `main`.
2. OpenSpec change: proposal, specs, design, tasks. **Stop and get approval before writing code.**
3. Code and tests, then a check in a browser and a few calls to the real model.
4. Break each new safety rule on purpose in a copy of the repo and confirm that a test fails.
5. Update the README, including the results table and the number of tests.
6. Scan every new commit for keys, `.env`, databases, the gateway address and real personal data. The repo is public.
7. Push the branch, archive the change (`openspec archive <change> --yes`), merge into `main`, push `main`.

## 3. Answers needed

| Question | Needed for | Why it matters |
|---|---|---|
| Which second model can be used? | Step 6 | At least two models are required. The current key was only granted `deepseek-flash`; `qwen-3.7-flash` was refused with HTTP 403. **Ask for access early.** |
| Input and output price per 1 million tokens of both models? | Steps 6 and 7 | Without prices every cost is shown as unknown, so the cost columns, one alert and the monthly estimate cannot be filled. |
| Should northstar get a lead user? | Optional | Carol's proposals can never be approved today. The README states this as a demo limit. |

## 4. Step 5: failure handling (TC9, TC10)

Done; see "Failures and kill switches" in the README and the archived OpenSpec change `add-failure-handling`.

## 5. Step 6: evaluation and alerts (TC11)

Built, and run with `deepseek-flash`; see "Evaluation" and "Alerts" in the README. Still open:

- [ ] **Second model.** Run `make eval-quick MODEL=name`, then `make eval MODEL=name`. Read every failed run, and add the reasons and the choice of model to the README.
- [ ] **Prices** of both models in `eval/models.json`, with source and date. Then run `make eval-report` and copy the table into the README; a test compares the two.
- [ ] Update the TC11 row in the README, archive the OpenSpec change `add-evaluation`.

## 6. Step 7: proposal, evidence and final README

**Goal:** a reviewer can check everything by reading one file or running one command, and the client gets an answer to "Can we go live?".

### Tasks

- [ ] **7.1 `docs/proposal.md`, at most 3 pages.** Cover:
  - **Problem and scope:** the user's job, cost of a wrong answer, assumptions, non-goals, questions for the client.
  - **Pattern:** what is RAG, tool calling, workflow or agent, and why nothing simpler is enough.
  - **Data:** ingestion, versions, permissions, tenant isolation.
  - **Reliability:** validation, citations, stop conditions, fallback, escalation.
  - **Security:** data flow with trust boundaries, assets and attackers; for each threat one preventive, detective and recovery control; personal data, retention and where the provider stores data.
  - **Evaluation:** cases, thresholds, feedback after launch.
  - **Operations:** sync, streaming or queue per request type; cache and what its key contains; versions and rollback of prompt, model, tools and documents; metrics; alerts.
  - **Cost:** monthly estimate for an assumed volume such as 2,000 questions a day, from the tokens measured in step 6; cost per successful task.
  - **Roadmap:** the smallest first release, then what each later one adds and the condition to move on.
- [ ] **7.2 `docs/architecture.md`.** One Mermaid diagram of the production system that marks timeouts, retry, queue, cache with its key, fallback, versions and the path when parts fail.
- [ ] **7.3 `docs/evidence/`.** `sample-trace.json` exported from a real run with an approval, plus logs or screenshots for the failure paths. Use invented data only and scan the files.
- [ ] **7.4 README.** Move the results table to the top and add an evidence column with links, one row for each of TC1 to TC12. Link the proposal, architecture, evaluation and attack table. State the choice of framework and why.
- [ ] **7.5 Clean check.** Clone the repo into a new folder and follow only the README: setup, start, seed, tests, quick evaluation and every demo flag.
- [ ] **7.6 Final scan** of the whole history, then delete this file.
- [ ] **7.7 Submit.** Invite the reviewer to the GitHub repo.

### Limits the proposal must be honest about

- The login has no password. SSO is needed before any real use.
- Names, e-mail addresses and phone numbers are not masked.
- A poisoned policy that uses allowed values can only be caught by the approver, and there is no record of who uploaded a document.
- The search compares every passage in Python, which suits small data only.
- Runs, sessions and the audit log are in one SQLite file, and restart recovery assumes a single server process.
- Routing understands clear English requests only.
- Each request is handled on its own; a reply such as "P3" to a question from the agent has no effect.
- Old data is never deleted; there are no retention rules.
