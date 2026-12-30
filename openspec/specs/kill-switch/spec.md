# kill-switch Specification

## Purpose
Lets an operator stop the agent, or all ticket creation, at once and without a deploy, while questions are still answered.

## Requirements

### Requirement: Switch off the agent
While `AGENT_ENABLED` is off, the system MUST NOT start an agent run. It SHALL answer ticket requests with RAG and tell the user that the agent is off and that no ticket was created.

#### Scenario: Ticket request while the agent is off
- **WHEN** the agent is off and `alice` asks to open a ticket
- **THEN** the route is `rag`, the model receives no tools and no proposal is stored
- **AND** the response explains that no ticket was created
- **AND** the trace has a guardrail step `kill_switch`

#### Scenario: Question while the agent is off
- **WHEN** the agent is off and `alice` asks a question
- **THEN** she gets the same answer as before, without a notice

#### Scenario: Proposal that was already waiting
- **WHEN** the agent is off and `dave` approves a proposal from before
- **THEN** the ticket is created, because a person decides here and not the agent

### Requirement: Switch off ticket creation
While `TICKET_CREATION_ENABLED` is off, the system MUST NOT create any ticket. It SHALL answer ticket requests with RAG as when the agent is off, and approving SHALL return 503 and leave the run as it is.

#### Scenario: Approval while ticket creation is off
- **WHEN** ticket creation is off and `dave` approves a waiting run
- **THEN** the system returns 503 with an explanation, no ticket exists and the run still waits
- **AND** the audit log records the refused attempt

#### Scenario: Rejection while ticket creation is off
- **WHEN** ticket creation is off and `dave` rejects a waiting run
- **THEN** the run is `rejected` as usual

### Requirement: Works on the next request
The system MUST read the switches and demo flags again for every request. A change in the `.env` file SHALL take effect without a restart, and a value that is neither clearly on nor clearly off MUST turn off the agent or ticket creation.

#### Scenario: Off and on again
- **WHEN** an operator sets `AGENT_ENABLED=false` in `.env`, and later sets it back to `true`
- **THEN** the next ticket request after each change behaves accordingly, in the same server process

#### Scenario: Typing error
- **WHEN** the file contains `AGENT_ENABLED=flase`
- **THEN** the agent is off
