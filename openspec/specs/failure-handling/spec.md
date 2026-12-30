# failure-handling Specification

## Purpose
Decides what happens when the model or the ticket system is slow, broken or unreachable, so that a user gets search results or an honest status, never an invented success.

## Requirements

### Requirement: Time limit for the whole call
The system MUST end each attempt to call the model or the ticket system when its configured time is over, even if the other side keeps the connection busy. A model call inside an agent run MUST also respect the remaining time of the run.

#### Scenario: Model keeps the connection open
- **WHEN** the model API sends blank lines but no reply until the time limit has passed
- **THEN** the call ends as a timeout close to the limit

#### Scenario: Slow ticket system
- **WHEN** the ticket system does not answer in time during an approval
- **THEN** the run is `escalated` with reason `ticket_error` and the message says that the ticket is not confirmed

#### Scenario: Ticket appears after the timeout
- **WHEN** the ticket system creates the ticket after the time limit, and `dave` approves again
- **THEN** the run becomes `completed` with the ID of that ticket and no second ticket exists

### Requirement: Retry only network errors
The system SHALL repeat a call that failed because the other side could not be reached, up to the configured number of retries, with a growing pause between attempts. It MUST NOT retry timeouts after a connection was made, HTTP error responses or unusable replies. The trace SHALL show every attempt.

#### Scenario: Short network problem
- **WHEN** the first attempt to call the model fails on the network and the second one works
- **THEN** the user gets a normal answer
- **AND** the trace shows a failed and a successful model step

#### Scenario: Error that a retry cannot fix
- **WHEN** the model API answers with HTTP 403, or the reply times out
- **THEN** the call is not repeated

#### Scenario: Run is nearly out of time
- **WHEN** the next pause would end after the time limit of the run
- **THEN** the system does not try again

#### Scenario: Ticket system unreachable
- **WHEN** the ticket system cannot be reached during an approval
- **THEN** every retry uses the same idempotency key
- **AND** if all of them fail, the run is `escalated` with reason `ticket_error`

### Requirement: Search results when the model gives no answer
When the model is unavailable, too slow or returns an unusable reply, the system SHALL return the relevant passages the user may see, each with a link to its document, and MUST state that this is not an answer. This SHALL apply to RAG runs, to agent runs that end with `model_error` or `timeout`, and to `/api/ask`.

#### Scenario: Question while the model is down
- **WHEN** `alice` asks about working from home and the model times out
- **THEN** the run is `escalated` with reason `model_error`
- **AND** the response contains the remote work passage with a link and no answer text

#### Scenario: Ticket request while the model is down
- **WHEN** `alice` asks for a ticket and the model cannot be reached
- **THEN** the message says that no ticket was created
- **AND** the response contains passages that match the request, if there are any

#### Scenario: Answer with invented citations
- **WHEN** the model cites a passage that was not retrieved
- **THEN** its text is not shown and the user gets the search results

#### Scenario: Nothing relevant found
- **WHEN** the model is down and no passage is relevant
- **THEN** the response has no passages and says so

#### Scenario: Following a link
- **WHEN** `alice` opens a link from the results
- **THEN** she sees the text of the document with the passage marked
- **AND** `carol` sees no text when she opens the same link

### Requirement: Circuit breaker for the model
After the configured number of failed calls in a row, the system MUST stop calling the model until the configured pause is over, and then let a single call test it. Network errors, timeouts, HTTP 429 and HTTP 5xx SHALL count as failures.

#### Scenario: Model keeps failing
- **WHEN** the configured number of calls has failed and another question arrives during the pause
- **THEN** the model is not called and the user gets the search results at once
- **AND** the trace has a guardrail step `circuit_breaker`

#### Scenario: Model works again
- **WHEN** the pause is over and the test call succeeds
- **THEN** the following requests use the model normally

#### Scenario: Several requests after the pause
- **WHEN** several requests arrive at once after the pause
- **THEN** only one of them calls the model until its result is known

#### Scenario: Wrong API key
- **WHEN** the model API answers with HTTP 401 or 403
- **THEN** this does not count toward the breaker

### Requirement: Demo flags
The system SHALL offer flags, off by default, that simulate a model timeout and an unreachable ticket system. The model flag MUST work without an API key and MUST NOT send anything to the provider.

#### Scenario: Simulated model timeout
- **WHEN** the server runs with `FAKE_MODEL_TIMEOUT=1` and no API key, and `alice` asks a question
- **THEN** she gets the search results as in a real timeout

#### Scenario: Simulated ticket system failure
- **WHEN** `TICKET_SYSTEM_DOWN=1` is set and `dave` approves a run
- **THEN** the run is `escalated` with reason `ticket_error` and no ticket exists
