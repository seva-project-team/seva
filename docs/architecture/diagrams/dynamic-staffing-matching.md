# Dynamic view: a coordinator fills a shift with the staffing board and smart matching

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
sequenceDiagram
  autonumber
  participant K as Coordinator (NGO A)
  participant A as API
  participant B as Matching broker
  participant S as Scheduling service
  participant DB as Database
  K->>A: open staffing board for shift
  A->>DB: NGO A roster (RLS)
  A-->>K: applied, invited, waitlist, confirmed, checked in, verified, 3 seats open
  A-->>K: next steps: offer 1 applicant, offer 1 waitlisted, invite suggested people
  K->>A: show suggested volunteers
  A->>B: match(shift)
  B->>S: free or busy for each candidate?
  S-->>B: free / busy only, never where
  B->>B: hard rules out, score skills, member, cause, language, nearby, fairness
  B-->>A: ranked people with plain factors (weights match-v1)
  A-->>K: "has maths 40%, speaks Kannada 20%..."
  K->>A: offer to the top two
  A->>DB: offers, through Steward and outbox
  Note over K,DB: someone refused because of a clash at NGO B stays "invited" on A's board, with no reason
```
