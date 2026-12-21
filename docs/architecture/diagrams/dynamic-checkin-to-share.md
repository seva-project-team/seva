# Dynamic view: QR check-in to verified hours, certificate and share link

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
sequenceDiagram
  autonumber
  participant K as Coordinator (NGO A)
  participant A as API
  participant DB as Database
  participant V as Volunteer
  participant X as Someone with the link
  K->>A: show check-in code for shift
  A->>DB: checkin_code (hash only, 10 min, NGO A RLS)
  A-->>K: link + QR, refreshed every 5 min
  V->>A: scan code (optional: one location reading)
  A->>DB: find code by hash, V holds a confirmed place on this shift?
  A->>DB: one checkin per place, near / not near only
  A-->>V: checked in (hours not yet certified)
  K->>A: verify attendance
  A->>DB: service_record verified (this is NGO A's certificate)
  V->>A: create share link (7, 30, 90 or 365 days)
  A->>DB: share_link (token hash only)
  A-->>V: link + QR, shown once
  X->>A: open link
  A->>DB: match hash, fixed fields only
  A-->>X: name, NGO, activity, date, hours, status
  Note over K,X: NGO A withdraws the certificate or V switches the link off: the link shows the true status at once
```
