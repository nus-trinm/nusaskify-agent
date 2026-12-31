# Proposal

## Why

The client asked: "The demo looks great. Can we go live?" The app and its measurements exist, but the answer does not. A reviewer also has to be able to check every requirement by reading one file or running one command; today the results are at the end of a README of more than 500 lines, and there is no saved evidence.

## What Changes

- `docs/proposal.md`, at most 3 pages: the answer to the client, with scope, risks, controls, cost and a roadmap.
- `docs/architecture.md`: one diagram of the production system. It shows what exists today and what is still missing.
- `docs/evidence/`: a sample trace of a real run with an approval, screenshots of the main cases and failure paths, and the output of the test cases.
- README: the results table moves to the top, with one row per assignment case and a link to its evidence. Setup and demo commands follow.
- Details about search and chunking move from the README to `docs/retrieval.md`.
- A script that exports a trace, and tests that find broken links, a missing case, or private data in the evidence.
- A check in a fresh clone that follows only the README.

The app itself does not change.

## Capabilities

### New Capabilities

- `project-documentation`: what a client and a reviewer can find in the repo, and how it is kept correct.

### Modified Capabilities

None.

## Impact

- **Files:** `docs/`, `README.md`, `scripts/export_trace.py`, tests.
- **Model calls:** up to 20 with `deepseek-flash`, for the sample trace, two screenshots and the quick evaluation in the fresh clone.
- **Depends on:** the evaluation of step 6. TC11 stays "partly done" in the results table until a second model is evaluated.
