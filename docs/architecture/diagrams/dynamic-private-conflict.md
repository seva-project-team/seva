# Dynamic view: private conflict handling

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
sequenceDiagram
  autonumber
  participant P as Priya (phone)
  participant C as Commitments
  participant S as Scheduling service
  participant DB as Database
  participant B as NGO B view
  P->>C: accept A, Sat 9-11
  C->>S: free 9-11?
  S-->>C: free
  C->>DB: lock seat, save Commitment A
  P->>C: accept B, Sat 10-12
  C->>S: free 10-12?
  S-->>C: busy (no reason)
  C-->>P: clash, try 2-4 pm
  C-->>B: application withdrawn, no reason
  P->>C: accept B, 2-4 pm
  C->>S: free 2-4 pm?
  S-->>C: free
  C->>DB: lock seat, save Commitment B
  C-->>B: Priya confirmed, 2-4 pm
```
