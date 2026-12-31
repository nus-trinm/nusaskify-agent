# alerts Specification

## Purpose
Tells an operator about a data leak between tenants or an unusual cost, from the data the app already stores.

## Requirements

### Requirement: Alert on passages of another tenant
The check MUST report every passage that was returned or sent to the model during the last 24 hours and belongs to a tenant other than the one of the request. It SHALL cover runs, `/api/ask` and `/api/search`, and name the request and the passage without showing any text.

#### Scenario: Leak
- **WHEN** a request of `acme` returned a passage of a `northstar` document
- **THEN** the check reports the request, the passage ID and both tenants, and exits with an error

#### Scenario: Normal use
- **WHEN** every request returned passages of its own tenant only
- **THEN** the check reports nothing

#### Scenario: Reused passage ID
- **WHEN** a passage was deleted and its ID now belongs to a document of another tenant that was uploaded after the request
- **THEN** the check does not report it

### Requirement: Alert on unusual cost
The check SHALL report when the model cost of the last hour is more than twice the usual cost. The usual cost is the average of the hours with model calls in the 7 days before. Unknown costs MUST NOT count as zero.

#### Scenario: Cost jump
- **WHEN** the usual cost is 0.10 USD per hour and the last hour cost 0.25 USD
- **THEN** the check reports both values and exits with an error

#### Scenario: Too little history
- **WHEN** there are fewer than 3 earlier hours with model calls
- **THEN** the check does not report a cost jump

#### Scenario: Prices not configured
- **WHEN** model calls of the last hour have tokens but no cost
- **THEN** the check says that the cost cannot be judged, instead of staying silent
