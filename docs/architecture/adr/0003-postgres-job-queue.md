# ADR-003: Use a PostgreSQL job table with leases instead of a workflow engine

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-REL-001, REQ-REL-002, REQ-AGT-001

**In plain words.** Background work is a row in a table. A worker 'borrows' a row for a short time (a lease); if the worker dies, the lease runs out and another worker picks the row up.

## Context

Seva needs durable background work that survives restarts (M1 item 4). Tools such as Temporal or Celery with Redis would add servers to run and learn. V2 says to start with a PostgreSQL job table with leases and an outbox, and to adopt a workflow engine only with a documented need.

## Decision

LaneTask rows hold status, attempt, deadline, next wake-up, lease owner and lease expiry. Workers claim due rows with SELECT ... FOR UPDATE SKIP LOCKED, set a lease (30 seconds by default) and renew it while working. Failures retry with bounded backoff; repeated failures move to a dead-letter review queue.

## Alternatives considered

- **Temporal or another workflow engine.** Excellent durability, but another server and a new programming model; revisit only if the job table becomes a bottleneck.
- **Celery with Redis or RabbitMQ.** Adds a broker, and a message in the broker can disagree with the database; the outbox pattern would still be needed.

## Consequences

- Good: Jobs and business data change in the same transaction, so they can never disagree.
- Good: Nothing extra to install; easy to inspect with SQL.
- Cost: Polling adds a little latency (about one second by default).
- Cost: Very high job volumes would need tuning or a dedicated engine later.
