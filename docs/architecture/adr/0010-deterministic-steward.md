# ADR-010: Enforce policy with a deterministic Steward

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AGT-004, REQ-AGT-005, REQ-AGT-006

**In plain words.** Before any agent sends, books or commits anything, a rule-checker written in plain code says yes, no or ask a human. A model can give advice but can never overrule a no.

## Context

Safe autonomy is a top quality goal: zero unauthorized actions in tests. Language models can be tricked or can hallucinate tool arguments.

## Decision

Every side effect becomes an ActionRequest evaluated by the Steward, which returns allow, deny or ask with a reason and rule version. It cannot grant itself privileges. Policy, tenant state, consent and resource version are rechecked immediately before execution. A human decision binds to exact action, audience, parameters, expiry and version; changed scope invalidates it; a one-time decision never becomes a permanent rule.

## Alternatives considered

- **Let the model decide what is allowed.** Not testable and vulnerable to prompt injection.
- **Check permissions only when the plan is made.** Things change between planning and acting: suspensions, revoked consent, new versions.

## Consequences

- Good: Every verdict is explainable and reproducible.
- Good: Hard safety guarantees independent of the model.
- Cost: Policies must be written and versioned explicitly.
- Cost: Some legitimate actions will ask a person until rules are tuned.
