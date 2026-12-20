# Dynamic view: durable work and restart

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
sequenceDiagram
  autonumber
  participant K as Coordinator
  participant A as API
  participant DB as Database
  participant W as Worker
  participant S as Steward
  participant M as Mail (sim)
  K->>A: goal: 50 people
  A->>DB: Run + Manager task
  W->>DB: claim (lease 30 s)
  W->>DB: write lane tasks
  W->>S: invite 12 people?
  S-->>W: allow, rule v3
  W->>DB: outbox row, key K
  W->>M: send, idempotency key K
  M-->>W: accepted, ref M-81
  Note over W: worker restarts before marking key K sent
  W->>DB: reclaim after lease
  W->>M: look up key K
  M-->>W: already sent, ref M-81
  W->>DB: mark K sent
  DB-->>K: screen: 12 invited, 0 duplicates
```
