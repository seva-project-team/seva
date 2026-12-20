# ADR-021: Route Manager suggestions to lane owners, checked by the Steward

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AGT-010

**In plain words.** The Manager may suggest a better way for a lane to work, but the person who owns that lane decides: accept, edit or dismiss. Seva counts how often suggestions are accepted.

## Context

Principle 9 asks for evidence-based improvement. The project lead approved Manager suggestions with owner control and a Steward check.

## Decision

A suggestion names the lane, the proposed change and its evidence. The Steward checks it before the owner sees it; denied suggestions are logged, never shown. The owner accepts, edits or dismisses. Accepted or edited changes are rechecked and stored as a new configuration version that can be rolled back. Accept, edit and dismiss rates per lane appear in Insights. Suggestions never expand authority, modify code or train across agencies.

## Alternatives considered

- **Let the Manager change lanes itself.** Silent changes erode trust and can expand authority.
- **No suggestions.** Loses a cheap source of improvement.

## Consequences

- Good: Measured, reversible improvement.
- Cost: Owners get extra items to review; suggestion volume must be capped.
