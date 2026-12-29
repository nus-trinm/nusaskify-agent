# Spec Delta

## ADDED Requirements

### Requirement: Trace the approval and the ticket creation
The system SHALL add the decision and the ticket creation to the trace of the original run, also after a restart. The approval step SHALL show how long the proposal waited, and this time MUST be reported separately from model, retrieval and tool latency.

#### Scenario: Approved run
- **WHEN** `dave` approves a run that waited for ten minutes
- **THEN** its trace continues with an approval step of about ten minutes and a tool step for the ticket creation
- **AND** the step numbers continue from the original run

#### Scenario: Blocked by a control
- **WHEN** a ticket control blocks a run
- **THEN** the trace contains a guardrail step with the name of the control and the reason
