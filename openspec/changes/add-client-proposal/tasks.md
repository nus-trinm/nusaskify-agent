# Tasks

## 1. Proposal and architecture

- [ ] 1.1 Write `docs/proposal.md`; verify that all nine topics are covered, that every number can be traced, and that it prints on at most 3 pages
- [ ] 1.2 Write `docs/architecture.md`; verify that the diagram renders on GitHub's Mermaid version and marks timeouts, queue, retry, cache key, fallback, versions and the degradation path
- [ ] 1.3 Compare both documents with the code; verify that nothing planned is described as existing

## 2. Evidence

- [ ] 2.1 Add `scripts/export_trace.py`; verify that a user cannot export the run of someone else
- [ ] 2.2 Record the sample trace with the real model, from request to approved ticket
- [ ] 2.3 Take the screenshots and save the output of the test cases; look at every image before committing it

## 3. README

- [ ] 3.1 Move the results table to the top with one row per case and evidence links; verify each result against its test or file
- [ ] 3.2 Move the search details to `docs/retrieval.md`; verify that nothing is lost and all line links are correct
- [ ] 3.3 Put all setup, test, evaluation and demo commands in one section
- [ ] 3.4 Add tests for missing cases, broken links and private data in the evidence; verify that each fails when it should

## 4. Final checks

- [ ] 4.1 Follow only the README in a fresh clone, including the quick evaluation and every demo flag; fix what does not work as written
- [ ] 4.2 Scan the whole history and all evidence files, including images, for keys, internal addresses, local paths and real personal data
- [ ] 4.3 When TC11 is complete, delete `docs/next-steps.md`
