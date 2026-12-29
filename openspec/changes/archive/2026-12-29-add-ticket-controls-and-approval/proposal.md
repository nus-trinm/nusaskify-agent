# Proposal

## Why

The agent can propose a ticket, but nothing checks who asked or what was proposed, and nobody can approve it. This change adds those checks in code, lets a lead approve or reject a proposal, and creates exactly one ticket for each approval.

## What Changes

- Only the `support` role can request tickets. The check runs before the model is called, so a blocked request costs nothing.
- Each tenant has a fixed list of priorities (`P3`, `P4`) and teams. A proposal outside the list is rejected, never corrected.
- A lead of the same tenant can list, approve or reject waiting proposals, also after a server restart. Nobody can approve their own request.
- Approval creates a ticket in a fake ticket system behind its own module. A run becomes `completed` only when that system returns a ticket ID.
- Approving twice, at the same time or after an error, never creates a second ticket.
- Every proposal, blocked request, approval, rejection and ticket creation is written to an append-only audit log.
- The UI gets an approval list for leads. The trace shows how long a proposal waited and the ticket creation.
- **BREAKING**: ticket requests from `viewer` and `lead` users, which reached the agent before, now end as `rejected`.

## Capabilities

### New Capabilities

- `ticket-controls`: who may request a ticket and which ticket values are allowed.
- `ticket-approval`: how a waiting proposal is approved or rejected, and how one approval leads to exactly one confirmed ticket.
- `audit-log`: which decisions are recorded, and that records cannot be changed.

### Modified Capabilities

- `agent-runs`: proposals must pass the ticket controls; a run can now become `completed` with a ticket ID; a restart during ticket creation is handled separately.
- `run-tracing`: traces include the approval wait and the ticket creation.

## Impact

- **Code:** new `src/tickets/`; new files in `src/controls/`; changes to `src/agent/`, `src/api/runs.py`, `src/tracing/`, `src/db.py`, `static/` and `README.md`.
- **API:** adds `GET /api/agent/runs`, `POST /api/agent/runs/{id}/approve`, `POST /api/agent/runs/{id}/reject` and `GET /api/agent/runs/{id}/audit`.
- **Database:** adds the `approvals`, `tickets` and `audit_log` tables; existing tables do not change. Proposals made before this change cannot be approved and must be requested again.
- **Dependencies:** no new libraries.
