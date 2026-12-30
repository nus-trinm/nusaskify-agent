# Spec Delta

## ADDED Requirements

### Requirement: Unknown cost of failed model calls
The system MUST report the cost of a run as unknown if a model call timed out or returned an unusable reply, because the provider may charge for it.

#### Scenario: Model call times out
- **WHEN** a model call in a run times out and prices are configured
- **THEN** the cost of the run is reported as unknown, not as zero
