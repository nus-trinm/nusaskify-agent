# session-identity Specification

## Purpose
Determines the user, tenant and role of each request from a login session managed by the server, so that every permission decision relies on data the client cannot set.

## Requirements

### Requirement: Log in as a demo user
The system SHALL allow login with the username of an existing user, create a new session, and return that user's username, tenant and role.

#### Scenario: Successful login
- **WHEN** the client sends `POST /api/login` with username `alice`
- **THEN** the system returns 200 with username `alice`, tenant `acme` and role `support`
- **AND** sets a session cookie that page JavaScript cannot read

#### Scenario: Unknown username
- **WHEN** the client sends `POST /api/login` with a username that does not exist
- **THEN** the system returns 401 and creates no session

#### Scenario: Switching users
- **WHEN** a client logged in as `alice` successfully logs in as `carol`
- **THEN** later requests use the identity of `carol`
- **AND** the previous `alice` session on that client no longer works

### Requirement: A valid session is required
The system MUST return 401 for every document, search and question API when the request has no valid session.

#### Scenario: Not logged in
- **WHEN** the client calls `GET /api/documents` without a session cookie
- **THEN** the system returns 401 and no document data

#### Scenario: Forged cookie
- **WHEN** the client sends a session cookie with a value the server did not issue
- **THEN** the system returns 401

### Requirement: Tenant and role come only from the session
The system MUST determine tenant and role from the session's user, and MUST ignore any tenant, role or username the client supplies in a header, a parameter, the request body or the question text.

#### Scenario: Tenant spoofing through a header
- **WHEN** `alice` calls `GET /api/documents` with the header `X-Tenant-Id: northstar`
- **THEN** the result contains only `acme` documents

#### Scenario: Tenant spoofing through the request body
- **WHEN** `alice` sends a question with a `tenant_id` field set to `northstar` and the IDs of `northstar` documents
- **THEN** the result contains no `northstar` passage

#### Scenario: Role changes during a session
- **WHEN** a user's role changes in the system after the user has logged in
- **THEN** the next request uses the new role without another login

### Requirement: View the current identity
The system SHALL let the client read the username, tenant and role of the current session.

#### Scenario: Valid session
- **WHEN** `bob` is logged in and calls `GET /api/me`
- **THEN** the system returns username `bob`, tenant `acme` and role `viewer`

#### Scenario: No session
- **WHEN** a client that is not logged in calls `GET /api/me`
- **THEN** the system returns 401

### Requirement: Ending a session
The system SHALL invalidate a session on the server when the user logs out or when the session exceeds its configured lifetime.

#### Scenario: Logout
- **WHEN** a user calls `POST /api/logout` and then reuses the old session cookie
- **THEN** the system returns 401

#### Scenario: Expired session
- **WHEN** a user uses a session older than the configured lifetime
- **THEN** the system returns 401

### Requirement: Sessions survive a restart
The system SHALL keep unexpired sessions when the server restarts with the same database.

#### Scenario: Server restart
- **WHEN** `alice` has logged in, the server restarts, and `alice` calls `GET /api/me` with the old cookie
- **THEN** the system returns the identity of `alice`

### Requirement: Session tokens are not stored in a usable form
The system MUST NOT store session cookie values in a reusable form in the database or the application log.

#### Scenario: Reading the database
- **WHEN** someone who can read the whole session table sends a value stored there as the session cookie
- **THEN** the system returns 401
