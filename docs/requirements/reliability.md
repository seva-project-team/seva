# Reliability

Area code `REL`. Status of every requirement: Accepted, 2026-12-20.

## REQ-REL-001: Job leases and recovery

- **Priority:** M1
- **Source:** V2 §2, §8; ADR-003

Background work shall use a PostgreSQL job table with expiring leases so a crashed worker's tasks are reclaimed.

**Acceptance criteria**

- Given a worker dies holding a lease, when the lease expires, then another worker resumes the task.

## REQ-REL-002: Bounded retries and dead-letter review

- **Priority:** M1
- **Source:** V2 §8

Failures shall retry with bounded backoff and move to a dead-letter review queue after the limit.

**Acceptance criteria**

- Given a task failing beyond its limit, when retried, then it moves to dead-letter review and is visible to admins.

## REQ-REL-003: Transactional outbox with idempotency keys

- **Priority:** M1
- **Source:** V2 §8; ADR-012

Side effects shall be written to an outbox in the same transaction as their cause, each with a stable per-action idempotency key.

**Acceptance criteria**

- Given a lane decides to invite, when the transaction commits, then exactly one outbox row with key K exists.

## REQ-REL-004: Restart without duplicates

- **Priority:** M1
- **Source:** V2 §2.4; ADR-012

After a worker restart, queued or in-flight invitations shall not be duplicated.

**Acceptance criteria**

- Given an invitation queued, when the worker restarts, then exactly one invitation is delivered.

## REQ-REL-005: Reconcile before retry

- **Priority:** M1
- **Source:** V2 §8

After a timeout following submission, the system shall reconcile by provider reference before retrying, and stop for validation when delivery cannot be reconciled; it never promises exactly-once external delivery.

**Acceptance criteria**

- Given the calendar times out after booking, when retried, then no second booking is made.

## REQ-REL-006: Recovery scenarios

- **Priority:** M2
- **Source:** V2 §9 scenario B

The system shall recover from a calendar timeout after a booking, a duplicate webhook and a disconnected mail account without duplicate meetings or invitations.

**Acceptance criteria**

- Given scenario B with injected faults, when run, then 0 duplicate meetings and 0 duplicate invitations occur.

