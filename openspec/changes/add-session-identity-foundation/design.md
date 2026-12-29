# Design

## Context

For the motivation, see proposal.md, Why. Constraints from the current code:

- The whole backend is in `app/main.py` (341 lines). The tenant enters every tenant-scoped endpoint through a single dependency, `tenant_header`, so there is only one point to replace.
- The 7 existing tests patch names directly in `app.main` (`DB_PATH`, `embed`, `llm_chat`, `retrieve`). Splitting the module would silently disable those patches if the code used `from x import y`.
- The database is SQLite, its tables are created at startup, and there is no migration tool.

## Goals / Non-Goals

**Goals:**

- Every tenant-scoped endpoint receives an authenticated user object instead of a tenant string.
- The directory structure has room for the agent, controls, resilience and tracing in later steps.
- Reviewers can run the tests without an API key or an embedding model download.

**Non-Goals:**

- Passwords, SSO, user management, per-document permissions.
- The agent, tickets, approval, audit log, sensitive data masking and retries (steps 2-5).
- Changes to the RAG algorithm or to how LLM errors are reported.

## Decisions

### 1. Sessions live in the database; the cookie holds only a random token

`POST /api/login` creates a token with `secrets.token_urlsafe(32)`, sends it in an `HttpOnly`, `SameSite=Strict` cookie, and stores only its SHA-256 hash in the `sessions` table. Each request joins `sessions` with `users` to get the current tenant and role.

- *`X-User` header:* simpler, but the client can set it just like `X-Tenant-Id`.
- *Signed cookie or JWT:* needs no table, but adds a secret, is hard to revoke, and the role in the token can be stale.

Step 3 requires approving a ticket after a server restart, and database sessions already support that.

### 2. The demo login has no password

The client sends only a username. The README and the UI must state clearly that the login is simulated. What this demonstrates is identity flowing from the server's session to the permission checks; a real deployment would only replace the login step with SSO. A shared demo password would add no security because it would have to be published in the README.

### 3. A single place determines identity

`src/controls/identity.py` has `current_user`, which returns an immutable `User(username, tenant_id, role)` or raises 401. Endpoints get the user through this dependency and pass `user.tenant_id` down to `retrieve`. No other module reads the cookie or an identity header.

### 4. Viewers cannot upload or delete

`src/controls/check_permission.py` has `check_document_write(user)`, which runs before the file content is processed. Without this rule, a read-only account could plant a malicious document in the sources the agent will rely on in step 4, or delete the whole tenant's policies. The ticket permission check in step 3 will live in the same file.

### 5. Module structure

```
src/main.py                  creates the app, initializes the database, mounts routers
src/config.py                reads .env
src/db.py                    connection, table creation, demo users
src/llm.py                   LLM calls
src/api/                     session.py, documents.py, ask.py
src/controls/                identity.py, check_permission.py
src/rag/                     parsing.py, embedding.py, chunking.py, retrieval.py, answer.py
```

Modules call each other through the module name (`embedding.embed(...)`, `config.DB_PATH`) and do not use `from ... import` for functions and settings. That way tests can still swap in fake models in one place.

### 6. Split the modules first, change identity second

The first commit only moves code and updates paths in the tests, still using `X-Tenant-Id`. A later commit switches to sessions. If a test breaks, it is immediately clear which change caused it. In the 7 existing tests, only the imports, the patch targets and the way of logging in may change; the assertions stay the same.

## Risks / Trade-offs

- [There is no password, so anyone who can open the page can log in as any user] → Run only on `127.0.0.1`, and state this in the README and in the limitations section of the final proposal.
- [The app runs over HTTP, so the cookie has no `Secure` flag] → Add a `SESSION_COOKIE_SECURE` setting, `false` by default, with a comment saying it must be enabled with HTTPS.
- [Moving code could accidentally change RAG behavior] → Separate the commits as in decision 6 and run the 7 existing tests after each one.
- [Old scripts or curl commands that use `X-Tenant-Id` will get 401] → Update `scripts/seed.py` and the README examples in the same change.
- [`query_logs` still stores the full question] → Existing risk, handled in step 4. Until then, use fake data only.

## Migration Plan

The two new tables are created with `CREATE TABLE IF NOT EXISTS`, so an existing `data.db` keeps working. Demo users are loaded with `INSERT OR IGNORE`. To roll back, revert the branch; the extra tables do not affect the old version.
