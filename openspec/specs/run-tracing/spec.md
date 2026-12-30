# run-tracing Specification

## Purpose
Records what happened in each run so that a reviewer can explain its result, latency and cost, without turning the trace into a copy of sensitive data.

## Requirements

### Requirement: One trace per run
The system SHALL record each run with its user, tenant, route, status, reason, model, prompt version and creation time, and SHALL record its model, retrieval, tool and guardrail steps in order under the run ID.

#### Scenario: Agent run with one search
- **WHEN** a run searches once and then proposes a ticket
- **THEN** its trace lists a model step, a retrieval step, a model step and a tool step in that order

#### Scenario: RAG run
- **WHEN** a run uses the `rag` route and finds a relevant passage
- **THEN** its trace lists one retrieval step and one model step

#### Scenario: Run that fails
- **WHEN** a run fails during its second model call
- **THEN** the trace still contains every step up to the failure, and the failed step has an error

### Requirement: Latency, tokens and cost
Each step SHALL have a latency, and each model step SHALL have input and output tokens. The trace SHALL include totals for tokens, cost, and latency split into retrieval, model, tool and approval wait.

#### Scenario: Reading a trace
- **WHEN** `alice` calls `GET /api/agent/runs/{id}/trace` for her run
- **THEN** the response lists each step with its latency and tokens, followed by the totals

#### Scenario: Estimated tokens
- **WHEN** a model reply has no token usage
- **THEN** the step shows the estimate and marks it as estimated

#### Scenario: Price not configured
- **WHEN** no model price is configured
- **THEN** the cost is reported as unknown, not as zero

### Requirement: Traces hold no sensitive content
The system MUST NOT store the user's message, prompts, model replies, search queries or document text in runs or trace steps. Steps SHALL refer to passages by ID. The only free text stored is the proposed ticket, on the run itself.

#### Scenario: Searching the trace tables
- **WHEN** a run finishes for a message that contains a unique phrase and the model does not repeat it in a proposal
- **THEN** the phrase does not appear in the stored run or in any of its steps

#### Scenario: Errors from the model API
- **WHEN** the model API returns an error whose body repeats the prompt
- **THEN** the step stores only an error type and status code

### Requirement: Trace the approval and the ticket creation
The system SHALL add the decision and the ticket creation to the trace of the original run, also after a restart. The approval step SHALL show how long the proposal waited, and this time MUST be reported separately from model, retrieval and tool latency.

#### Scenario: Approved run
- **WHEN** `dave` approves a run that waited for ten minutes
- **THEN** its trace continues with an approval step of about ten minutes and a tool step for the ticket creation
- **AND** the step numbers continue from the original run

#### Scenario: Blocked by a control
- **WHEN** a ticket control blocks a run
- **THEN** the trace contains a guardrail step with the name of the control and the reason

### Requirement: Unknown cost of failed model calls
The system MUST report the cost of a run as unknown if a model call timed out or returned an unusable reply, because the provider may charge for it.

#### Scenario: Model call times out
- **WHEN** a model call in a run times out and prices are configured
- **THEN** the cost of the run is reported as unknown, not as zero
