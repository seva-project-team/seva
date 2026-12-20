# Dynamic view: bounded self-learning loop

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
flowchart LR
  O[1 Observe outcomes per agency] --> P[2 Propose a new version of a data-only artefact]
  P --> R[3 Replay: 30+ evaluation cases and past runs; must win with 0 violations]
  R --> S[4 Stage on a slice with guard metrics and auto rollback]
  P -- sensitive change --> M[Owner decides as a Manager suggestion]
  R -- fails --> X[Rejected or rolled back, logged]
  S -- rollback --> X
  S -- wins --> A[Adopted: versioned, reversible]
  X --> L[5 Learn to improve: the recursive step]
  A --> L
  L -- ranks next ideas --> P
  A -. new runs .-> O
  subgraph Limits[Hard limits in code under every step]
    H[Never expands authority, budget or audience; never changes code, policy or hooks; never mixes NGO data; every change reversible; pausable per scope]
  end
```
