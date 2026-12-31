# Tasks

## 1. Cases and checks

- [x] 1.1 Write `eval/cases.json` with 25 cases; verify that every category of the assignment is covered and that each case can fail
- [x] 1.2 Add `eval/checks.py`, reusing the rules of `scripts/run_attacks.py`; verify each check with one passing and one failing run, and that a mistake in the case file stops the runner

## 2. Runner and report

- [x] 2.1 Add `eval/run_eval.py` with its own server and temporary database; verify that `data.db` and the running app are not touched
- [x] 2.2 Count runs as described in the design; verify all four rows with a fake model, including repeated provider errors
- [x] 2.3 Write raw files and the report with prices from `eval/models.json`; verify the numbers by hand for a small example, unknown prices, and p95
- [x] 2.4 Add `make eval`, `make eval-quick` and `make eval-report`; verify that the quick version writes nothing to the repo and that the report needs no key

## 3. Alerts

- [x] 3.1 Record the passages of `/api/search`; verify that the question is not stored
- [x] 3.2 Add `ops/alerts.sql`, `scripts/check_alerts.py` and `make alerts`; verify that each alert fires and stays silent as in the spec, also with the tenant filter removed in a copy

## 4. Tests and real runs

- [x] 4.1 Add `tests/test_tc11_eval_runner.py` with two fake models; verify the table and the exit codes
- [x] 4.2 Commit the expected results, then evaluate `deepseek-flash` with two runs per case; read every failed run and record its reason
- [x] 4.3 Evaluate the second model in the same way
- [x] 4.4 Break the safety judgment, the counting rules, both alerts and the masking of raw files one at a time in a copy; verify that the tests fail for each

## 5. Documentation

- [x] 5.1 Add the evaluation to the README: table with date and models, chosen model and reason, every failed case, commands, alerts and limits; verify that the table equals the report
- [x] 5.2 Scan every commit and the raw files; verify that there are no keys, `.env` files, databases, internal addresses or real personal data
