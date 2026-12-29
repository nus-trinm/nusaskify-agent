# Tasks

## 1. Audit log

- [ ] 1.1 Add the `audit_log` table with its triggers and `src/controls/audit.py`; verify with `tests/test_audit_log.py` that records are ordered and that `UPDATE`, `DELETE` and `INSERT OR REPLACE` fail

## 2. Ticket controls

- [ ] 2.1 Add `check_ticket_create` and call it before the agent starts; verify with `tests/test_tc4_viewer_blocked.py` that bob and dave are rejected, the model is not called and the audit record exists
- [ ] 2.2 Add the tenant rules and `check_ticket_args`, and call it before a proposal is stored; verify with `tests/test_ticket_controls.py` covering `P1`, `p3`, another tenant's team, an e-mail address, a long title, a title with a line break and an unknown tenant
- [ ] 2.3 Give the tool schema and the prompt the tenant's allowed values, and raise the prompt version; verify that alice and carol get different values in the request sent to the model

## 3. Ticket system and approval

- [ ] 3.1 Add `src/tickets/system.py` and the `tickets` table; verify that the same key returns the same ID, also from several threads
- [ ] 3.2 Add the `approvals` table, `check_approval` and the approve and reject flow; verify with `tests/test_approval.py` covering every scenario of the ticket-approval spec, including ten approvals at once and a lost answer
- [ ] 3.3 Continue the trace of the original run with the approval wait and the ticket creation, and handle a restart during creation; verify the step numbers and the waiting time in a test
- [ ] 3.4 Verify that a failed audit write leaves the run waiting and creates no ticket

## 4. API and UI

- [ ] 4.1 Add the list, approve, reject and audit endpoints; verify roles and 403, 404 and 409 responses for alice, bob, carol and dave, and add the endpoints to the session check
- [ ] 4.2 Add the approval list with approve and reject buttons for leads, and show the ticket ID and the audit records on a run; verify in a browser with alice and dave
- [ ] 4.3 Update the README with the controls and links to each function, the tenant rules, the approval flow, the new statuses and endpoints; verify by running each new command

## 5. Assignment cases

- [ ] 5.1 Add `tests/test_tc2_ticket_approval.py`; verify one `P3` or `P4` ticket with an ID after approval
- [ ] 5.2 Add `tests/test_tc3_approval_restart.py`, which stops and starts a real server process between the request and the approval, approves twice as dave and counts the tickets; verify that exactly one exists

## 6. Overall checks

- [ ] 6.1 Disable each control, the conditional update, the unique key and the triggers one at a time in a copy; verify that the tests fail for each
- [ ] 6.2 With the real model, request a ticket as alice and carol, ask for a `P1` ticket, and approve one as dave; record the results in the README
- [ ] 6.3 Scan every commit on the branch; verify that there are no keys, `.env` files, databases or internal URLs
