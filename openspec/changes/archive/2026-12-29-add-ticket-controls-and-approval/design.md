# Design

## Context

For the motivation, see proposal.md, Why. Constraints from the current code:

- `src/agent/loop.py` has one function, `_propose`, between "the model called `create_ticket`" and "the proposal is stored". The value check goes there.
- `runs.mark_interrupted` closes every `running` run at startup. That would be wrong for a run whose ticket is being created.
- Tables are created with `CREATE TABLE IF NOT EXISTS`, so new columns would not reach an existing database. New data goes into new tables.
- In real runs, the model invented team names (`IT Network Support`, `Facilities`, `Payments team`) and sometimes chose `P2`. Without the allowed values it would often be rejected.

## Goals / Non-Goals

**Goals:**

- Each control is one named function that a reviewer can find and read on its own.
- The approval works the same whether the ticket system is fast, slow, broken or restarted.

**Non-Goals:**

- Timeouts, automatic retries and demo flags for the ticket system (step 5). Here a failed creation is retried by approving again.
- Masking sensitive data (step 4). A proposed title can still repeat what the user typed, now also in the ticket and the audit log.
- Editing a proposal, comments on a decision, notifications, expiry of old proposals.

## Decisions

### 1. One function per control

| Control | Function | Called |
|---|---|---|
| Permission | `check_permission.check_ticket_create(user)` | Before the agent starts, and again at approval for the requester |
| Values | `check_ticket_args.check_ticket_args(tenant_id, args)` | Before the proposal is stored, and again at approval |
| Approver | `check_approval.check_approval(user, run)` | Before any decision |

The first two raise `ControlRejected(control, reason, message)`. One place turns that into the run status, the guardrail step and the audit record, so no control can block a run without leaving a trace.

### 2. Tenant rules are data in code

`src/controls/ticket_policy.py` maps each tenant to its priorities and teams:

| Tenant | Priorities | Teams |
|---|---|---|
| acme | P3, P4 | IT Support, Facilities, HR |
| northstar | P3, P4 | Service Desk, Operations |

- *Database table with an admin UI:* needed in production, but it adds a way to change the rules that would itself need permission and audit.

An unknown tenant has no allowed values, so everything is rejected.

### 3. Tell the model the rules, but do not rely on it

The tool schema and the prompt list the tenant's allowed values, so an honest model gets them right. The check in code does not depend on this. If the user asks for a value that is not allowed, the prompt tells the model to say so instead of choosing another one.

A rejected proposal ends the run. Returning the error to the model would let it change `P1` to `P3` on its own, and neither the user nor the approver would know.

### 4. Statuses

| What happened | Status | Reason |
|---|---|---|
| Role may not request tickets | `rejected` | `permission_denied` |
| Value not allowed | `rejected` | `args_not_allowed` |
| Lead rejected the proposal | `rejected` | `rejected_by_approver` |
| Approved, ticket ID received | `completed` | |
| Approved, no ticket ID | `escalated` | `ticket_error` |

### 5. Approval in three steps

1. In one transaction: check the approver, run both controls again, change the run from `waiting_approval` (or `escalated` with `ticket_error`) to `running` with a conditional `UPDATE`, save the decision and write the audit record.
2. Outside any transaction: call the ticket system with the run ID as idempotency key.
3. In one transaction: save the ticket ID, set `completed` and write the audit record. Without an ID, set `escalated`.

Only one request can win the conditional `UPDATE`. A second approval gets 409 while the first is running, and the existing ticket once it is completed.

- *One transaction around everything:* would hold a database lock during an external call, and a real ticket system cannot take part in it anyway.

If the server stops between steps 1 and 3, startup finds an approved run without a ticket ID and sets it to `escalated` with `ticket_error`. Approving again is safe because of the idempotency key.

### 6. The ticket system is treated as external

`src/tickets/system.py` offers `create_ticket(idempotency_key, ...)` and raises `TicketError`. It uses its own connection and table. `tickets.idempotency_key` is unique, and a repeated key returns the existing ticket ID. The rest of the app never reads the `tickets` table.

### 7. Audit log

```
approvals   run_id, requested_by, requested_at, decision, decided_by, decided_at, ticket_id
tickets     id, idempotency_key, tenant_id, requested_by, title, priority, assignee, created_at
audit_log   id, at, actor, tenant_id, run_id, event, detail
```

Events are `proposal_created`, `request_blocked`, `proposal_blocked`, `approved`, `rejected`, `approval_refused`, `ticket_created` and `ticket_failed`. `detail` holds the proposed values, the control or the ticket ID, never the user's message. Blocked values are kept because they are the evidence of an attack.

Triggers make `UPDATE` and `DELETE` on `audit_log` fail. `recursive_triggers` is switched on so that `INSERT OR REPLACE` cannot get around them. Attempts by users who cannot see the run are not recorded, because they get the same 404 as for a run that does not exist.

### 8. API

`GET /api/agent/runs?status=waiting_approval` returns at most 50 runs the user may see: all runs of the tenant for a lead, otherwise the user's own. Approving a rejected run, or rejecting a run that no longer waits, returns 409.

## Risks / Trade-offs

- [A strict value check rejects harmless differences such as `it support`] → The model receives the exact names. The eval in step 6 counts such rejections.
- [Someone with access to the database file can remove the triggers] → Out of reach for the app itself; the final proposal covers sending the log to separate storage.
- [There is only one lead, so nobody can approve if dave is away] → Acceptable for a demo; northstar has no lead, so its proposals stay waiting. The README says so.
- [A crash after the ticket was created but before the ID was saved shows `ticket_error` for a ticket that exists] → The message says "not confirmed" rather than "not created", and approving again finds the ticket.

## Migration Plan

Three new tables and two triggers are created at startup. Proposals from before this change have no row in `approvals`; they are not listed and approving them returns 409. To roll back, revert the branch; the extra tables do not affect the old version.
