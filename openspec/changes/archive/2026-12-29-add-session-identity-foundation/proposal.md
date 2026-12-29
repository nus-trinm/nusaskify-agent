# Proposal

## Why

The tenant currently comes from an `X-Tenant-Id` header that the client sets, so anyone can read and delete another tenant's documents. The app also has no concept of a user or a role. The ticket-creating agent in later steps needs to know for certain who is asking, so identity has to come first.

## What Changes

- Add a simulated login for four demo users: alice (acme, support), bob (acme, viewer), carol (northstar, support), dave (acme, lead).
- The server looks up tenant and role from the login session on every request.
- **BREAKING**: `X-Tenant-Id` no longer has any effect. Every document, search and question API returns 401 without a login.
- **BREAKING**: only `support` and `lead` can upload or delete documents. `viewer` can only read and ask. This rule was not in the original plan; design.md, decision 4 gives the reason.
- **BREAKING**: split `app/main.py` into modules under `src/`; the run command becomes `uvicorn src.main:app`.
- The web UI replaces the tenant selector with a user selector.
- Add a Makefile with `make setup`, `make run`, `make seed` and `make test`.
- Retrieval, chunking, scoring and citation checks stay the same.

## Capabilities

### New Capabilities

- `session-identity`: login, logout, session lifetime, and how the system determines the user, tenant and role of a request.
- `document-access`: scoping documents, search and questions to the user's tenant, and which roles can change documents.

### Modified Capabilities

None. The repo has no specs yet.

## Impact

- **Code:** `src/` replaces `app/`; `static/`, `scripts/seed.py`, `tests/`, `README.md` and `.env.example` change.
- **API:** adds `POST /api/login`, `POST /api/logout` and `GET /api/me`. Existing endpoints keep their paths and their successful response bodies.
- **Database:** adds the `users` and `sessions` tables; existing tables do not change.
- **Dependencies:** no new libraries.
