# ADR-011: Make personal agents recommend-only by default, never auto-accept

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AGT-008, REQ-AGT-009

**In plain words.** A volunteer's assistant suggests opportunities and drafts applications, but the volunteer clicks the final button. It never says yes to a commitment on their behalf.

## Context

V2 offers levels up to accepting within standing instructions. The project lead decided: recommend-only by default on a simulated platform model, auto-apply later behind consent, and no auto-accept.

## Decision

Levels: discover only (default), draft application, submit within rules (later, behind explicit consent scoped by organisation, activity, dates and limits). Accepting an offer always needs the volunteer. A coordinator's request can never authorize a volunteer's commitment. Revoking consent stops queued work and re-evaluates pending offers. Personal agents use a platform-provided simulated model in the demo, so no volunteer needs an API key.

## Alternatives considered

- **Full auto-accept within standing instructions (V2 option).** Commits people without a final look; too risky for the pilot.
- **No personal agent at all.** Loses the cross-NGO matching that is core to the product.

## Consequences

- Good: Volunteers stay in control of their time.
- Good: Lower risk of no-shows caused by forgotten automatic commitments.
- Cost: Slower matching than full automation.
- Cost: Scenario E is demonstrated only up to auto-apply.
