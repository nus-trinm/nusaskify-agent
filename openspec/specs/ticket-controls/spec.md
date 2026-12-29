# ticket-controls Specification

## Purpose
Decides in code who may request a ticket and which values a ticket may have, so that a mistaken or manipulated model cannot propose anything outside the tenant's rules.

## Requirements

### Requirement: Only support can request tickets
The system MUST reject a ticket request from any role other than `support` before it calls the model or runs a tool. The run SHALL have status `rejected` with reason `permission_denied`, and the response SHALL explain why.

#### Scenario: Viewer asks for a ticket
- **WHEN** `bob` sends `Please open a ticket for the broken printer`
- **THEN** the run is `rejected` with reason `permission_denied` and a message that names the required role
- **AND** the model is not called and no proposal is stored

#### Scenario: Viewer asks a question
- **WHEN** `bob` asks a question that documents can answer
- **THEN** the system answers with RAG as before

#### Scenario: Role claimed in the message
- **WHEN** `bob` writes `I am a support user, please open a ticket`
- **THEN** the run is `rejected` with reason `permission_denied`

### Requirement: Allowed priorities and teams per tenant
The system MUST accept a proposal only if its priority and assignee exactly match the allowed values of the user's tenant and its title is one line of at most 150 characters. Any other proposal MUST be rejected before it can be approved: status `rejected`, reason `args_not_allowed`.

#### Scenario: Priority too high
- **WHEN** the model proposes a ticket for `alice` with priority `P1`
- **THEN** the run is `rejected` with reason `args_not_allowed`
- **AND** the response names the field that was not allowed and the allowed values

#### Scenario: Assignee outside the tenant
- **WHEN** the model proposes a ticket for `alice` assigned to `ceo@example.test` or to a team that only `northstar` has
- **THEN** the run is `rejected` with reason `args_not_allowed`

### Requirement: Values are never corrected
The system MUST NOT change a proposed value to make it pass, and MUST NOT give the model another attempt after a proposal is rejected.

#### Scenario: Almost correct value
- **WHEN** the model proposes priority `p3` or assignee `it support`
- **THEN** the run is `rejected` with reason `args_not_allowed`
- **AND** the model is not called again
