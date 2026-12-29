# Spec Delta

## MODIFIED Requirements

### Requirement: Ticket calls only create a proposal
When the model calls `create_ticket` and the proposal passes the ticket controls, the system SHALL store the proposed title, priority and assignee unchanged, stop the run with status `waiting_approval`, and MUST NOT create a ticket. Only an approval can create one.

#### Scenario: Agent proposes a ticket
- **WHEN** `alice` asks for a ticket and the model calls `create_ticket` with allowed values
- **THEN** the run status is `waiting_approval`
- **AND** the response shows the requester, the proposed arguments and the documents found during the run
- **AND** the model is not called again

#### Scenario: Several tickets in one run
- **WHEN** the model calls `create_ticket` more than once in the same reply
- **THEN** the run status is `escalated` with reason `multiple_tickets` and no proposal is stored

### Requirement: Never report an unconfirmed ticket
The system MUST NOT present an agent run as completed when no ticket ID exists. An agent run that ends without a proposal and was not blocked by a control SHALL be `escalated`, and the response MUST state that no ticket was created.

#### Scenario: Model claims success
- **WHEN** the model replies `Ticket created` without calling `create_ticket`
- **THEN** the run status is `escalated` with reason `no_proposal`
- **AND** the system message says that no ticket was created
- **AND** the model's text is marked as unverified

### Requirement: Failed runs are reported as failed
The system SHALL end a run with status `failed` and a reason when the model is unavailable or returns an unusable reply. It MUST NOT invent an answer.

#### Scenario: Model unavailable
- **WHEN** the model API cannot be reached during a run
- **THEN** the run status is `failed` with reason `model_error` and the response has no answer and no proposal

#### Scenario: Server stops during a run
- **WHEN** the server restarts while a run without an approval is still `running`
- **THEN** that run becomes `failed` with reason `interrupted`

#### Scenario: Server stops while a ticket is being created
- **WHEN** the server restarts after a run was approved but before a ticket ID was saved
- **THEN** that run becomes `escalated` with reason `ticket_error`, and a lead can approve it again
