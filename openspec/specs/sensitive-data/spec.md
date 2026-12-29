# sensitive-data Specification

## Purpose
Keeps card numbers, passwords and keys away from the model, the logs and the stored data, while the rest of the user's request is still handled.

## Requirements

### Requirement: Mask user text first
The system MUST replace card numbers, passwords and keys in a user's question or message with a placeholder before it routes, searches, stores or sends the text. This SHALL apply to every endpoint that accepts such text, and the request MUST continue instead of being blocked.

#### Scenario: Card number in a ticket request
- **WHEN** `alice` sends `Please open a ticket: my card 4111 1111 1111 1111 was declined`
- **THEN** the model receives `[card number removed]` in place of the number
- **AND** the run continues as it would without the number

#### Scenario: Password in a question
- **WHEN** `alice` sends `My password is Hunter2! and I cannot log in from home`
- **THEN** the model receives neither `Hunter2!` nor any part of it

#### Scenario: Endpoints outside the agent
- **WHEN** the same text is sent to `/api/ask` or `/api/search`
- **THEN** the value is not searched for, stored or sent to the model

### Requirement: Which values are masked
The system SHALL mask:
- 13 or more digits written as a card number, with or without spaces, dots or dashes, whether or not the check digit is valid;
- a value given as a password, passcode, PIN, security code, secret, token or API key;
- keys and tokens with a well-known format.

#### Scenario: Written in different ways
- **WHEN** a message contains `4111-1111-1111-1111`, `4111111111111111`, `3782 822463 10005` or `1234 5678 9012 3456`
- **THEN** each of them is masked completely

#### Scenario: Ordinary text
- **WHEN** a message contains a date range, a phone number, an amount, `How often must I change my password?` or `My password is expired`
- **THEN** nothing is masked

### Requirement: Mask everything sent to the model
The system MUST mask card numbers and known key formats in every message it sends to the model API, whatever the source of the text.

#### Scenario: Card number in a document
- **WHEN** a retrieved document contains a card number
- **THEN** the model receives the passage with a placeholder instead of the number

### Requirement: Nothing sensitive is stored
Runs, trace steps, approvals, tickets, the audit log, the query log and the server's log output MUST NOT contain a masked value. A proposed ticket whose title contains a card number or a known key format MUST be rejected with reason `args_not_allowed`.

#### Scenario: Searching all stored data
- **WHEN** a user sent a card number and a password through every endpoint
- **THEN** neither value appears in the database file or in the output of the server

#### Scenario: Model rebuilds a number
- **WHEN** the model proposes a title that contains a full card number
- **THEN** the run is `rejected` with reason `args_not_allowed`
- **AND** the audit log shows the blocked title with a placeholder

### Requirement: Tell the user and the reviewer
The response SHALL name the kinds of data that were removed, and the trace SHALL contain a guardrail step with the kinds and their count. Neither may contain the removed value.

#### Scenario: Masked request
- **WHEN** a message with one card number is handled
- **THEN** the response and the UI state that a card number was removed
- **AND** the trace has a guardrail step `mask_sensitive` with one card number
