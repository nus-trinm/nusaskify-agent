# ticket-approval Specification

## Purpose
Puts a person between the agent's proposal and the ticket system, and makes sure that one approval leads to exactly one ticket that really exists.

## Requirements

### Requirement: Leads see waiting proposals
The system SHALL let a lead list the runs of their tenant that wait for approval. Each entry MUST show who asked, when, the proposed title, priority and assignee, and the documents found during the run.

#### Scenario: Lead opens the list
- **WHEN** `alice` has a waiting proposal and `dave` lists the waiting runs
- **THEN** the list contains the run with its requester, arguments and documents

#### Scenario: Source document was deleted
- **WHEN** a document behind a waiting proposal has been deleted
- **THEN** the entry states that some sources are no longer available

#### Scenario: Other users
- **WHEN** `carol` or `bob` lists the waiting runs
- **THEN** the list contains no run of `alice`

### Requirement: Who can decide
The system MUST let only a lead of the run's tenant approve or reject it, and MUST NOT let anyone decide on their own request.

#### Scenario: Requester tries to approve
- **WHEN** `alice` approves her own run
- **THEN** the system returns 403 and the run still waits for approval

#### Scenario: User who cannot see the run
- **WHEN** `bob` or `carol` approves the run of `alice`
- **THEN** the system returns 404 and the run still waits for approval

### Requirement: Approval creates a confirmed ticket
When a lead approves a waiting run, the system SHALL create a ticket from the stored proposal without calling the model. The run MUST become `completed` only after the ticket system returns a ticket ID, and the response SHALL include that ID.

#### Scenario: Successful approval
- **WHEN** `dave` approves the waiting run of `alice`
- **THEN** one ticket exists with the title, priority and assignee that `dave` saw
- **AND** the run is `completed` and shows the ticket ID and who approved it

#### Scenario: Ticket system returns no ID
- **WHEN** the ticket system fails or answers without a ticket ID
- **THEN** the run is `escalated` with reason `ticket_error` and the message says that the ticket is not confirmed

### Requirement: Controls run again at approval
The system MUST check the requester's current role and the stored values again before it creates a ticket.

#### Scenario: Requester lost the role
- **WHEN** `alice` is no longer `support` when `dave` approves her run
- **THEN** the run is `rejected` with reason `permission_denied` and no ticket is created

#### Scenario: Stored proposal is no longer allowed
- **WHEN** the stored values are outside the tenant's current rules at approval
- **THEN** the run is `rejected` with reason `args_not_allowed` and no ticket is created

#### Scenario: Control blocks a repeated approval
- **WHEN** an earlier approval ended with `ticket_error` and a control blocks the next one
- **THEN** the run stays `escalated` with reason `ticket_error`, because the earlier attempt may have created the ticket

### Requirement: Approval survives a restart
The system SHALL keep waiting proposals in the database, so that they can be approved after the server restarts.

#### Scenario: Restart before approval
- **WHEN** the server restarts while the run of `alice` waits, and `dave` then approves it
- **THEN** the run is `completed` with a ticket ID

### Requirement: At most one ticket per run
The system MUST create at most one ticket for a run, no matter how often or how many times at once it is approved.

#### Scenario: Approved twice
- **WHEN** `dave` approves a run that is already `completed`
- **THEN** the system returns the same ticket ID and no second ticket exists

#### Scenario: Approved at the same time
- **WHEN** several approvals of the same run arrive at once
- **THEN** exactly one ticket exists

#### Scenario: Retry after an unknown result
- **WHEN** the ticket was created but the answer was lost, the run is `escalated`, and `dave` approves again
- **THEN** the run becomes `completed` with the ID of the existing ticket and no second ticket exists

### Requirement: Rejection is final
When a lead rejects a waiting run, the system SHALL set it to `rejected` with reason `rejected_by_approver`. A rejected run MUST NOT be approved later.

#### Scenario: Reject, then approve
- **WHEN** `dave` rejects a run and then tries to approve it
- **THEN** the second request returns 409 and no ticket exists

#### Scenario: Reject after completion
- **WHEN** `dave` rejects a run that is already `completed`
- **THEN** the system returns 409 and the ticket is unchanged
