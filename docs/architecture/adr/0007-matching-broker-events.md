# ADR-007: Match through a broker using typed events and opaque IDs

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-MKT-003, REQ-MKT-004, REQ-AGT-007

**In plain words.** NGOs and volunteers never read each other's data directly. A broker passes small, typed notes between them, using code numbers instead of names, like a post office that only reads the envelope.

## Context

V2 wants a public marketplace that brokers matches without pooling private rosters, with personal agents and NGO lanes coordinating durably.

## Decision

Personal agents, the broker and NGO lanes exchange events: OpportunityPublished, MatchProposed, InvitationOffered, OfferAccepted, CommitmentConfirmed, CommitmentCancelled and CreditVerified. Each carries event ID, schema version, actor scope, opaque subject, correlation and causation IDs, timestamp and a minimal payload. The broker authenticates the sender, checks authorization, validates the schema, filters on hard eligibility and ranks with explainable factors. It enforces contact frequency across agencies and never sends the same invitation twice.

## Alternatives considered

- **Agents call each other's APIs directly.** Couples workspaces and makes it easy to over-share.
- **A central matching table every NGO can query.** Pools private signals; V2 forbids it.

## Consequences

- Good: Clear audit trail of who learned what, when.
- Good: Workspaces can evolve independently.
- Cost: Event schemas must be versioned and validated.
- Cost: Debugging needs correlation IDs across events.
