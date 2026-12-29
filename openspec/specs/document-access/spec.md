# document-access Specification

## Purpose
Defines which documents a user can view, search and ask about based on their tenant, and which roles can add or delete documents.

## Requirements

### Requirement: Tenant isolation for documents
The system MUST let users list, view and delete only documents that belong to their own tenant. Requests for another tenant's document MUST get the same response as requests for a document that does not exist.

#### Scenario: Listing documents
- **WHEN** both `acme` and `northstar` have documents and `alice` calls `GET /api/documents`
- **THEN** the result contains only `acme` documents

#### Scenario: Access by another tenant's ID
- **WHEN** `alice` views the chunks of, or deletes, a `northstar` document by ID
- **THEN** the system returns 404 and the document is unchanged

### Requirement: Search and questions stay within the tenant
The system MUST exclude documents outside the user's tenant before scoring and selecting results, even when the client sends their IDs.

#### Scenario: Mixing IDs from two tenants
- **WHEN** `alice` searches with `top_k` set to 1 and an ID list containing one `acme` document and one `northstar` document that scores the same or higher
- **THEN** the result is a passage from the `acme` document

#### Scenario: Asking with another tenant's ID
- **WHEN** `alice` asks a question and sends only the ID of a `northstar` document
- **THEN** the system returns `not_enough_information` with no citations and no passages

### Requirement: Role-based document changes
The system MUST let only the `support` and `lead` roles upload or delete documents in their own tenant. Other roles MUST receive 403.

#### Scenario: Support uploads
- **WHEN** `alice` uploads a valid document
- **THEN** the system returns 201 and the document belongs to `acme`

#### Scenario: Viewer uploads
- **WHEN** `bob` uploads a valid document
- **THEN** the system returns 403 and does not store the document

#### Scenario: Viewer deletes
- **WHEN** `bob` deletes an `acme` document
- **THEN** the system returns 403 and the document still exists

#### Scenario: Viewer can still ask
- **WHEN** `bob` asks a question that an `acme` document answers
- **THEN** the system answers with citations
