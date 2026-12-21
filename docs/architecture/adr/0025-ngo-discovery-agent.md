# ADR-025: Park the NGO discovery agent; require human-approved first contact

- Status: Superseded by ADR-031 (timing only: the agent is now planned; the human-approved first contact rule stays)
- Date: 2026-12-20
- Requirements: REQ-NGO-006

**In plain words.** An agent could find NGOs from public lists and draft invitations, but a person must approve the first message to each NGO. This feature waits until after a pilot.

## Context

The project lead approved the idea, with outreach simulated and no real contact without his go-ahead, and later parked it until after a pilot.

## Decision

Design only: the agent searches public sources (for example NGO Darpan, NSS unit lists), records public contact and cause, drafts a personal invite that a platform admin approves, keeps a do-not-contact list, and pre-fills onboarding on yes. Not built in M1 or M2; any demo uses fictional NGOs.

## Alternatives considered

- **Bulk automated outreach.** Breaks anti-spam norms and trust.
- **Drop the idea.** Onboarding NGOs remains a growth bottleneck.

## Consequences

- Good: Growth path ready when the pilot succeeds.
- Cost: Registry data reuse terms must be checked first.
