# project-documentation Specification

## Purpose
Lets a client decide whether to go live, and lets a reviewer check every requirement without asking the author.

## Requirements

### Requirement: Answer to the client
The proposal document SHALL answer "Can we go live?" in its first paragraph and cover problem and scope, pattern, data, reliability, security, evaluation, operations, cost and roadmap. It MUST NOT be longer than 3 printed A4 pages.

#### Scenario: Reading only the first paragraph
- **WHEN** the client reads only the first paragraph
- **THEN** they know what can start now, what cannot, and what is missing

#### Scenario: Printing the document
- **WHEN** the document is printed on A4 with a font size of at least 10 pt
- **THEN** it has at most 3 pages

### Requirement: Honest claims
Every number in the proposal SHALL come from the evaluation, a price list or a stated assumption, and assumptions MUST be marked as such. The documents MUST say which parts of the production system do not exist yet.

#### Scenario: Checking the monthly cost
- **WHEN** a reviewer multiplies the assumed volume, the measured tokens and the prices
- **THEN** they get the monthly cost in the proposal

#### Scenario: Planned component
- **WHEN** a reader looks at the architecture diagram
- **THEN** existing and planned parts are marked differently

### Requirement: Results table first
The README SHALL start with a short description and a table with one row for each of TC1 to TC12: how to reproduce it, the result and a link to the evidence. A result MUST be reported as failed or partly done if the case is not fully met, with the reason.

#### Scenario: Case that is not complete
- **WHEN** only one model has been evaluated
- **THEN** the row of TC11 says that the case is partly done and why

#### Scenario: Missing row or broken link
- **WHEN** a case has no row, or a link in the README or in `docs/` points to a file that does not exist
- **THEN** a test fails

### Requirement: Evidence without private data
The evidence SHALL come from real runs of the app, say which model was used, and contain invented data only. It MUST NOT contain keys, the address of the provider, local paths or real personal data.

#### Scenario: Sample trace
- **WHEN** a reviewer opens the sample trace
- **THEN** they see a run from request to approved ticket, with latency, tokens and cost of each step, and without the text of the request

#### Scenario: Private data in the evidence
- **WHEN** a text file in the evidence contains a web address of a provider, a key or a local path
- **THEN** a test fails

### Requirement: Setup from the README alone
The README SHALL contain the exact commands to start the app, load the sample and attack documents, run the tests, run the evaluation and its quick version, and turn on every demo flag.

#### Scenario: Fresh clone
- **WHEN** someone clones the repo and follows only the README
- **THEN** every command works as written
