# audit-log Specification

## Purpose
Keeps a permanent record of who proposed, approved, rejected and created each ticket, so that every ticket can be traced back to the people and rules behind it.

## Requirements

### Requirement: Record every ticket decision
The system SHALL record who did what and when for each stored proposal, blocked request, blocked proposal, approval, rejection, refused approval attempt, created ticket and failed ticket creation.

#### Scenario: Approved ticket
- **WHEN** `alice` requests a ticket and `dave` approves it
- **THEN** the log shows the proposal by `alice`, the approval by `dave` and the created ticket with its ID, in that order and with times

#### Scenario: Blocked request
- **WHEN** a control blocks a request or proposal
- **THEN** the log shows the user, the name of the control and the reason

#### Scenario: Refused approval
- **WHEN** `alice` tries to approve her own run
- **THEN** the log shows the refused attempt by `alice`

#### Scenario: Repeated approval
- **WHEN** `dave` approves a `completed` run again
- **THEN** the log contains no second ticket creation

### Requirement: Audit records cannot be changed
The system MUST NOT allow existing audit records to be updated or deleted, including through direct database statements by the application.

#### Scenario: Attempt to change a record
- **WHEN** the application tries to update or delete an audit record
- **THEN** the database refuses and the record is unchanged

### Requirement: Decision and record belong together
The system MUST save a decision and its audit record together, so that neither exists without the other.

#### Scenario: Audit record cannot be written
- **WHEN** writing the audit record of an approval fails
- **THEN** the run still waits for approval and no ticket is created

### Requirement: Reading the audit log
The system SHALL show the audit records of a run to the users who can see that run, and MUST return 404 to everyone else.

#### Scenario: Lead reads the records
- **WHEN** `dave` reads the audit records of a run started by `alice`
- **THEN** the system returns them in order

#### Scenario: Other tenant
- **WHEN** `carol` reads the audit records of a run started by `alice`
- **THEN** the system returns 404
