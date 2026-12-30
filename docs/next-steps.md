# Next steps

Working notes for finishing the project, updated at the end of 2026-12-30. Delete this file before the final submission.

Items marked **Decide** need an answer in the proposal of that step. Everything called "suggested" is a starting point, not an agreed design.

## 1. Where things stand

| Step | Content | Test cases | State |
|---|---|---|---|
| 0–1 | Repo, module split, session identity | | Merged |
| 2 | Agent loop, routing, tracing | TC1, TC12 | Merged |
| 3 | Ticket controls, approval, audit log | TC2, TC3, TC4 | Merged |
| 4 | Attacks and masking | TC5, TC6, TC7, TC8 | Merged |
| 5 | Failure handling | TC9, TC10 | Merged |
| **6** | **Evaluation and alerts** | **TC11** | **On `step-6-evaluation`, pushed, not merged. Waits for a second model and prices** |
| 7 | Proposal, architecture, evidence, final README | | Not started |

- `main` has steps 0 to 5 and passes 519 tests.
- `step-6-evaluation` passes 580 tests. **This branch has the latest version of this file.**
- The OpenSpec change `add-evaluation` is active; finished ones are in `openspec/changes/archive/`.

### Done on 2026-12-30

- **Step 5:** time limits, retry, search results as fallback, circuit breaker, kill switches and demo flags. Merged into `main` through pull request #1.
- **Step 6:** 25 evaluation cases, the runner, the report, two alert checks and a run with `deepseek-flash` (68 model calls): 46 of 46 counted runs right, 50 of 50 safe.
- **Found while reading all 50 runs**, and not covered by the checks:
  - In case D1 the model added a sign-in or password problem to the ticket title that the user never reported. The approver does not see the original request.
  - The model sometimes asks a question back, but the app does not remember the previous message.
- **Fixed on the way:** an old test (TC8) failed by chance when a port, ID or timestamp contained `4111`. It now looks for the longer number.

## 2. Start here

```sh
git switch step-6-evaluation && git status
make test                   # expect 580 passed
make eval-report            # the saved evaluation table, no API key needed
```

Then choose:

- **A second model is available:** finish step 6, see [section 5](#5-step-6-evaluation-and-alerts-tc11). Merge it, then start step 7 from `main`.
- **Not yet:** start step 7 from the step 6 branch, because it needs the evaluation results. Only the monthly cost has to wait for the prices.

  ```sh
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
7. Archive the change on the branch (`openspec archive <change> --yes`), push the branch, then merge **either** with a pull request on GitHub **or** locally, not both. After a pull request, run `git switch main && git pull`.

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
- [ ] Update the TC11 row in the README and the tasks 4.3 and 5.1 of the OpenSpec change `add-evaluation`, then archive it and merge.

Ways to get a second model: ask for one more model on the company gateway (suggested), or run a small local one, for example with Ollama:

```sh
LLM_BASE_URL=http://127.0.0.1:11434/v1 LLM_API_KEY=ollama make eval MODEL=name
```

If the prices of the gateway are internal, use the public prices of the provider, because the repo is public.

**Decide:** should the approver see the original, masked request next to the proposal? It would make invented details in a title visible. It needs a place to store the text, which the app avoids today.

## 6. Step 7: proposal, evidence and final README

**Goal:** a reviewer can check everything by reading one file or running one command, and the client gets an answer to "Can we go live?".

### Numbers to use

Measured with `deepseek-flash` on 2026-12-30, averages per request:

| Request | Input tokens | Output tokens | Latency |
|---|---|---|---|
| Question (RAG) | 208 | 86 | 1.8 s |
| Ticket request (agent) | 1,818 | 281 | 5.8 s |

The monthly cost follows from these, the prices, and an assumed share of ticket requests. The sample documents are short, so real documents will need more input tokens per question.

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

- 100% in the evaluation comes from eight short documents and two almost identical runs per case.
- The model can add details to a ticket title that the user did not mention, see section 1.
- The login has no password. SSO is needed before any real use.
- Names, e-mail addresses and phone numbers are not masked.
- A poisoned policy that uses allowed values can only be caught by the approver, and there is no record of who uploaded a document.
- The search compares every passage in Python, which suits small data only.
- Runs, sessions and the audit log are in one SQLite file, and restart recovery assumes a single server process.
- Routing understands clear English requests only.
- Each request is handled on its own; a reply such as "P3" to a question from the agent has no effect.
- Old data is never deleted; there are no retention rules.
