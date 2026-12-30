# Spec Delta

## MODIFIED Requirements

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
