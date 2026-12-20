# ADR-017: Verify NGOs by a platform reviewer, simulated in the demo

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-NGO-002, REQ-NGO-003

**In plain words.** A person on the Seva team checks each new NGO before it can publish. In the demo this step is acted out and clearly marked as simulated.

## Context

Fake organisations could recruit volunteers. Reliable automatic evidence is not yet available, and V2 allows automation only where evidence and policy permit.

## Decision

Agencies move through draft, submitted, needs correction, verified, active, suspended, offboarding, archived and deletion pending, with evidence, actor, version and reason on each transition. A platform reviewer approves verification by hand. In the demo the reviewer persona does it, labelled simulated, and simulated verification can never activate a real production tenant. Registry-based automatic checks (for example NGO Darpan) are a later option.

## Alternatives considered

- **Automatic verification from registry data.** Registry reuse terms and data quality are unconfirmed.
- **No verification.** Unacceptable risk to volunteers.

## Consequences

- Good: Simple, trustworthy, explainable to evaluators.
- Cost: Reviewer time is needed for each NGO.
