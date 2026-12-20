# ADR-012: Send side effects through a transactional outbox with idempotency keys

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-REL-003, REQ-REL-004, REQ-REL-005

**In plain words.** Before sending a message, the worker writes it into an outbox table in the same save as its other changes. A dispatcher then sends each outbox row once, using a stable key so the provider can recognise repeats.

## Context

If a worker crashes after sending but before recording, a naive retry sends twice. V2 requires no duplicate effects and reconciliation by provider reference before retry.

## Decision

Outbox rows hold a stable per-action idempotency key, the payload, status and provider reference. They are written in the same transaction as lane progress. The dispatcher sends with the key, records the provider reference and marks the row sent. After a timeout it reconciles by key or reference before retrying. If delivery cannot be reconciled, the action stops for validation. Webhooks are signature-checked, replay-limited and deduplicated.

## Alternatives considered

- **Send directly from the lane, then save.** A crash in between causes duplicates or lost records.
- **Rely on 'exactly-once' claims from providers.** No provider can guarantee it end to end.

## Consequences

- Good: Crash-safe; proven by the restart test in M1.
- Good: A complete record of every external action.
- Cost: Adds a dispatcher and a reconcile path per connector.
- Cost: Slight delay between deciding and sending.
