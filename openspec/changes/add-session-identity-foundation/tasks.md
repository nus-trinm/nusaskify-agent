# Tasks

## 1. Split the modules without changing behavior

- [ ] 1.1 Move `app/main.py` into `src/` as described in design.md decision 5, replace `on_event` with lifespan, and delete `app/`; verify with `python -c "import src.main"` and that `git grep "app\.main"` matches only the README and `openspec/`
- [ ] 1.2 Update the imports and fake-model patch targets in `tests/test_app.py`; verify that the 7 tests pass and the diff changes no assertion
- [ ] 1.3 Add a Makefile with `setup`, `run`, `seed` and `test`, and update the run commands in the README; verify that `make test` passes without a `.env` and without downloading a model

## 2. Login sessions and identity

- [ ] 2.1 Add the `users` and `sessions` tables and load the four demo users; verify with a test that initializing the database twice still leaves only four users
- [ ] 2.2 Add `src/controls/identity.py` and the login, logout and me endpoints; verify with `tests/test_session_identity.py` covering the login, user switching, current identity, logout, expiry, restart and stored-token scenarios
- [ ] 2.3 Add `SESSION_TTL_HOURS` and `SESSION_COOKIE_SECURE` to `.env.example` with comments; verify with tests that change each value and check the session lifetime and the cookie flag

## 3. Apply identity to documents and questions

- [ ] 3.1 Replace `tenant_header` with `current_user` in every endpoint and switch the 7 existing tests to logging in; verify that the 7 tests pass with unchanged assertions and that `git grep -i "x-tenant-id" src static scripts` finds nothing
- [ ] 3.2 Add tests for tenant spoofing through the header, the request body and document IDs, plus a 401 test for each endpoint; verify that every related scenario in the two specs has a passing test
- [ ] 3.3 Add `check_document_write` and call it before processing the file; verify with `tests/test_document_access.py` using alice, bob and dave
- [ ] 3.4 Make `scripts/seed.py` log in as a user of each tenant; verify that all 5 sample documents load into an empty database

## 4. UI and documentation

- [ ] 4.1 Replace the tenant selector with a user selector, show the tenant and role, and hide the upload form and delete buttons for viewers; verify in a browser as alice, bob and carol
- [ ] 4.2 Update the README with the demo login, the user table, curl examples that use the cookie, and the no-password limitation; verify by running each README command again

## 5. Overall checks

- [ ] 5.1 Run `make test`, then `make run` and `make seed` on an empty database, log in, search and restart the server; verify that the old session still works and alice cannot see northstar documents
- [ ] 5.2 Scan every commit on the branch; verify that there are no keys, `.env` files, databases or internal URLs
