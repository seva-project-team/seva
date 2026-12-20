# Dynamic view: Manager suggestions

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
flowchart LR
  P[Manager proposes a change and its evidence for a lane] --> S{Steward check}
  S -- denied --> X[Blocked: reason logged; owner never sees it]
  S -- allowed --> O[Lane owner decides]
  O --> A[Accept]
  O --> E[Edit, then accept]
  O --> D[Dismiss]
  A --> V[Applied as a new version; edits rechecked]
  E --> V
  D --> N[Dismissed: reason optional; nothing changes]
  V -.-> R[(Accept, edit and dismiss rates per lane in Insights)]
  N -.-> R
```
