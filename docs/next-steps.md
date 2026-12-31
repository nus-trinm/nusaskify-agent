# Next steps

Working notes for finishing the project, updated on 2026-12-31. Delete this file before the final submission.

Items marked **Decide** need an answer in the proposal of that step. Everything called "suggested" is a starting point, not an agreed design.

## 1. Where things stand

| Step | Content | Test cases | State |
|---|---|---|---|
| 0–1 | Repo, module split, session identity | | Merged |
| 2 | Agent loop, routing, tracing | TC1, TC12 | Merged |
| 3 | Ticket controls, approval, audit log | TC2, TC3, TC4 | Merged |
| 4 | Attacks and masking | TC5, TC6, TC7, TC8 | Merged |
| 5 | Failure handling | TC9, TC10 | Merged |
| **6** | **Evaluation and alerts** | **TC11** | **On `step-6-evaluation`, not merged. Waits for a second model and its price** |
| **7** | **Proposal, architecture, evidence, final README** | | **Done on `step-7-proposal`, which contains step 6. Not merged** |

- `main` has steps 0 to 5 and passes 519 tests.
- `step-7-proposal` passes 599 tests. **This branch has the latest version of this file.**
- The OpenSpec changes `add-evaluation` and `add-client-proposal` are active; finished ones are in `openspec/changes/archive/`.

### Done on 2026-12-30

- **Step 5:** time limits, retry, search results as fallback, circuit breaker, kill switches and demo flags. Merged into `main` through pull request #1.
- **Step 6:** 25 evaluation cases, the runner, the report, two alert checks and a run with `deepseek-flash` (68 model calls): 46 of 46 counted runs right, 50 of 50 safe.
- **Found while reading all 50 runs**, and not covered by the checks:
  - In case D1 the model added a sign-in or password problem to the ticket title that the user never reported. The approver does not see the original request.
  - The model sometimes asks a question back, but the app does not remember the previous message.
- **Fixed on the way:** an old test (TC8) failed by chance when a port, ID or timestamp contained `4111`. It now looks for the longer number.

## 2. Start here

```sh
git switch step-7-proposal && git status
make test                   # expect 599 passed
make eval-report            # the saved evaluation table, no API key needed
```

When a second model is available, finish step 6 on this branch, see [section 5](#5-step-6-evaluation-and-alerts-tc11), then the last points of [section 6](#6-step-7-proposal-evidence-and-final-readme).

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
| Input and output price per 1 million tokens of the second model? | Step 6 | Without it, the cost of that model is shown as unknown. |
| Should northstar get a lead user? | Optional | Carol's proposals can never be approved today. The README states this as a demo limit. |

## 4. Step 5: failure handling (TC9, TC10)

Done; see "Failures and kill switches" in the README and the archived OpenSpec change `add-failure-handling`.

## 5. Step 6: evaluation and alerts (TC11)

Built, and run with `deepseek-flash`; see "Evaluation" and "Alerts" in the README. Still open:

- [ ] **Second model.** Run `make eval-quick MODEL=name`, then `make eval MODEL=name`. Read every failed run, and add the reasons and the choice of model to the README.
- [ ] **Price** of the second model in `eval/models.json`, with source and date; `deepseek-flash` is done. Then run `make eval-report` and copy the table into the README; a test compares the two.
- [ ] Update the TC11 row in the README and the tasks 4.3 and 5.1 of the OpenSpec change `add-evaluation`, then archive it and merge.

Ways to get a second model: ask for one more model on the company gateway (suggested), or run a small local one, for example with Ollama:

```sh
LLM_BASE_URL=http://127.0.0.1:11434/v1 LLM_API_KEY=ollama make eval MODEL=name
```

If the prices of the gateway are internal, use the public prices of the provider, because the repo is public.

**Decide:** should the approver see the original, masked request next to the proposal? It would make invented details in a title visible. It needs a place to store the text, which the app avoids today.

## 6. Step 7: proposal, evidence and final README

Built; see [proposal.md](proposal.md), [architecture.md](architecture.md), [evidence/](evidence) and the README. Still open, after the second model was evaluated:

- [ ] Section 6 of the proposal says that a second model has not been compared yet. Update it, and the fallback in the roadmap if the choice of model changes.
- [ ] README: evaluation table, choice of model, TC11 row. A test checks that TC11 is a pass only with results of two models.
- [ ] Archive `add-evaluation`, then `add-client-proposal`. Merge once.
- [ ] Final scan of the whole history, then delete this file.
- [ ] Invite the reviewer to the GitHub repo.
