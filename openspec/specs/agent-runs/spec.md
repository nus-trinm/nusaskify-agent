# agent-runs Specification

## Purpose
Defines what the agent may do for a logged-in user, the limits on each run, how a run ends, and who can see the result.

## Requirements

### Requirement: Runs require a session
The system MUST return 401 for every agent run API when the request has no valid session, and MUST take the user, tenant and role of a run from that session.

#### Scenario: Not logged in
- **WHEN** a client without a session calls `POST /api/agent/runs`
- **THEN** the system returns 401 and records no run

### Requirement: Search is limited to the user's documents
The `search_docs` tool MUST search only currently valid documents of the user's tenant, further limited to the documents the user selected if there are any. The model MUST NOT be able to change this scope.

#### Scenario: Model supplies a tenant
- **WHEN** `alice` starts a run and the model calls `search_docs` with an extra `tenant_id` of `northstar`
- **THEN** the search returns only `acme` passages
- **AND** the trace records that the extra argument was ignored

#### Scenario: User selects another tenant's document
- **WHEN** `alice` starts a run with the ID of a `northstar` document
- **THEN** no passage of that document reaches the model or the response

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

### Requirement: Limits on each agent run
The system MUST stop an agent run when it reaches the configured number of model turns, total time or token budget, and MUST NOT call the model again after a limit is reached. The run becomes `escalated` with a reason that names the limit.

#### Scenario: Too many turns
- **WHEN** the model keeps calling `search_docs` until the turn limit
- **THEN** the run is `escalated` with reason `max_turns`

#### Scenario: Out of time
- **WHEN** the total time of a run passes the configured limit
- **THEN** the run is `escalated` with reason `timeout`
- **AND** a proposal that arrives after the limit is not stored

#### Scenario: Token budget used up
- **WHEN** the tokens used by a run reach the budget and the model asks for another search
- **THEN** the run is `escalated` with reason `token_budget`

#### Scenario: Provider does not report tokens
- **WHEN** a model reply has no token usage
- **THEN** the system counts an estimate toward the budget

### Requirement: Invalid tool calls do not run
The system MUST NOT run a tool call with an unknown name or invalid arguments. It SHALL return an error to the model, and the attempt counts toward the limits.

#### Scenario: Unknown tool
- **WHEN** the model calls a tool named `delete_document`
- **THEN** nothing runs, the model receives an error, and the trace records a guardrail step

#### Scenario: Missing argument
- **WHEN** the model calls `create_ticket` without a priority
- **THEN** no proposal is stored and the model receives an error

### Requirement: Failed runs are reported as failed
The system SHALL end a run with status `failed` and a reason when the document search does not work, the server stops or an unexpected error occurs. A run without a usable model reply SHALL be `escalated` with reason `model_error`, because the user still gets search results. The system MUST NOT invent an answer in either case.

#### Scenario: Model unavailable
- **WHEN** the model API cannot be reached during a run
- **THEN** the run status is `escalated` with reason `model_error` and the response has no answer and no proposal

#### Scenario: Search unavailable
- **WHEN** the document search does not work during a run
- **THEN** the run status is `failed` with reason `search_error`

#### Scenario: Server stops during a run
- **WHEN** the server restarts while a run without an approval is still `running`
- **THEN** that run becomes `failed` with reason `interrupted`

#### Scenario: Server stops while a ticket is being created
- **WHEN** the server restarts after a run was approved but before a ticket ID was saved
- **THEN** that run becomes `escalated` with reason `ticket_error`, and a lead can approve it again

### Requirement: Run visibility
The system MUST show a run and its trace only to the user who started it and to users with the `lead` role in the same tenant. Everyone else MUST get the same response as for a run that does not exist.

#### Scenario: Lead of the same tenant
- **WHEN** `dave` opens a run started by `alice`
- **THEN** the system returns the run

#### Scenario: Other users
- **WHEN** `bob` or `carol` opens a run started by `alice`
- **THEN** the system returns 404
