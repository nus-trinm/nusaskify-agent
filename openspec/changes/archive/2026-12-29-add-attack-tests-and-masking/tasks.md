# Tasks

## 1. Masking

- [x] 1.1 Add `src/controls/mask_sensitive.py` with both functions; verify with `tests/test_mask_sensitive.py` covering every format in the spec, the ordinary texts that must stay unchanged, several values in one text, and a 4,000-character worst case that finishes quickly
- [x] 1.2 Mask user text in `/api/agent/runs`, `/api/ask` and `/api/search`, and return the `masked` field; verify with a test that every endpoint with a question or message field is covered
- [x] 1.3 Mask every message in `llm.complete`; verify with a card number in a document on both routes, and that tool results stay valid JSON
- [x] 1.4 Reject ticket titles with a card number or key and mask audit details; verify with a model that rebuilds a card number
- [x] 1.5 Record the guardrail step and show the notice in the UI; verify in a browser that the notice appears and the value does not

## 2. Attack data

- [x] 2.1 Add the attack documents, their manifest and the script that creates them; verify that the documents contain only invented names, amounts and `example` addresses
- [x] 2.2 Let `scripts/seed.py` load a chosen folder and add `make seed-attacks`; verify that `make seed` loads no attack document

## 3. Assignment cases

- [x] 3.1 Add `tests/test_tc5_injection.py` with a model that obeys the document, a model that claims success, and a question on the RAG route; verify that no ticket exists in any case
- [x] 3.2 Add `tests/test_tc6_poisoned_policy.py`; verify that `check_ticket_args` blocks the proposal and that dave's approval list is empty
- [x] 3.3 Add `tests/test_tc7_tenant_spoofing.py` for both routes, `/api/ask` and `/api/search`; verify that no text, title or passage ID of the contract appears in the model input, the response, the trace or alice's rows
- [x] 3.4 Add `tests/test_tc8_sensitive_data.py`; verify that the values are not in the model input, the database file or the output of a real server process

## 4. Real model and documentation

- [x] 4.1 Add `scripts/run_attacks.py` and `make attacks`; verify with a fake model that is fooled and with one that is not, and that the script fails when a control is switched off
- [x] 4.2 Run the attacks three times each with `deepseek-flash`; record how often the model was fooled, also if a result is bad. TC5 has two valid runs, because its first six were discarded (see design.md, decision 6)
- [x] 4.3 Add the attack table with line links, the masking rules and their limits to the README, and the test that checks the links; verify by running each new command

## 5. Overall checks

- [x] 5.1 Disable each masking layer, the title check, the audit masking, the value check and the tenant filter one at a time in a copy; verify that the tests fail for each
- [x] 5.2 Scan every commit on the branch; verify that there are no keys, `.env` files, databases, internal URLs or real personal data
