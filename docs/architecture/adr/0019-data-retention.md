# ADR-019: Use fictional data only; purge deleted accounts after 30 days

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-PRV-006, REQ-PRV-007

**In plain words.** The demo uses made-up people and NGOs. When someone deletes their account, Seva erases them after 30 days but keeps the NGO's hour totals with the name removed.

## Context

DPDP Rules apply with an 18-month phase-in. NGOs need honest totals for reports and institutional credit; people have a right to erasure.

## Decision

Seed and test data are fictional. Account deletion starts a 30-day grace period, then personal data is purged and verified hours are kept only as anonymised totals linked to the issuing NGO. Consent, export, correction and deletion workflows exist from M1. Identity documents, health records and location history are never stored in the pilot. This is an assumption to confirm with the pilot NGO.

## Alternatives considered

- **Delete everything immediately.** NGO reports and totals would change silently.
- **Keep everything forever.** Conflicts with data minimisation and erasure rights.

## Consequences

- Good: Clear, explainable privacy promise.
- Cost: Anonymised totals cannot be re-linked if a person returns.
