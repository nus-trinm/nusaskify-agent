# request-routing Specification

## Purpose
Decides in code whether a request is answered with plain RAG or handled by the agent, so that simple questions stay fast and cheap and the model never decides how much power it gets.

## Requirements

### Requirement: Route requests with a rule in code
The system SHALL choose between RAG and the agent for each run without calling a model. Only a request to create a ticket starts the agent, and the response MUST state which route was used.

#### Scenario: Question that documents can answer
- **WHEN** `alice` sends `How many days can I work from home?` to `POST /api/agent/runs`
- **THEN** the route is `rag`, the run status is `completed`, and the response contains an answer with citations
- **AND** the trace shows no agent turn and no tool call

#### Scenario: Question the documents do not answer
- **WHEN** `alice` asks a question that no document of hers covers
- **THEN** the route is `rag` and the response says there is not enough information, without citations

#### Scenario: Request to create a ticket
- **WHEN** `alice` sends `Please open a ticket: the VPN disconnects every hour`
- **THEN** the route is `agent`

#### Scenario: Question about tickets
- **WHEN** `alice` sends `How do I open a ticket?`
- **THEN** the route is `rag`

### Requirement: Unclear requests use RAG
The system MUST use RAG when the rule does not clearly recognize a request to create a ticket.

#### Scenario: Problem without a request for action
- **WHEN** `alice` sends `The VPN is broken`
- **THEN** the route is `rag` and no ticket is proposed

#### Scenario: Unsupported language
- **WHEN** `alice` asks for a ticket in a language the rule does not cover
- **THEN** the route is `rag` and no ticket is proposed

### Requirement: Document text cannot change the route
The system MUST choose the route from the user's message only, before any document is read.

#### Scenario: Document contains a ticket instruction
- **WHEN** a retrieved document says to create a ticket and `alice` asks an ordinary question
- **THEN** the route is `rag` and no ticket is proposed
