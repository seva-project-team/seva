# C4 level 3: API components

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
C4Component
  title API container components
  Container(web, "Web app", "React PWA")
  Container_Boundary(api, "API") {
    Component(auth, "Auth and tenant context", "FastAPI dependency", "Checks session and membership; sets user and agency on the DB connection so RLS applies")
    Component(per, "Personal space", "Module", "Profile, availability, calendar, passport, consent, share links")
    Component(mkt, "Marketplace", "Module", "Public search over allowlisted fields of verified NGOs")
    Component(agy, "Agency workspace", "Module", "Activities, people, Decisions, Insights, Settings, audit")
    Component(plat, "Platform admin", "Module", "Verification queue, suspension, health; no volunteer data")
    Component(com, "Commitments", "Domain service", "Apply, offer, accept, cancel; atomic seat and offer checks")
    Component(sch, "Scheduling service", "Restricted service", "The only cross-NGO view; answers free or busy, never why")
    Component(enq, "Job enqueuer", "Module", "Writes Run and LaneTask rows for the worker")
    Component(pas, "Passport and sharing", "Module", "Verified totals, certificates, share links with QR")
    Component(chk, "QR check-in", "Module", "Short-lived codes per shift; one check-in per place")
    Component(stf, "Staffing board and matching", "Module", "Stages per shift, next steps, ranked suggestions")
    Component(ins, "Insights and Learning", "Module", "Charts from records; learning loop controls")
  }
  ContainerDb(db, "Database", "PostgreSQL")
  Rel(web, auth, "Every request")
  Rel(auth, per, "Routes")
  Rel(auth, mkt, "Routes")
  Rel(auth, agy, "Routes")
  Rel(auth, plat, "Routes")
  Rel(per, com, "Accept, cancel")
  Rel(mkt, com, "Apply")
  Rel(agy, enq, "Goals")
  Rel(com, sch, "Free or busy?")
  Rel(com, db, "Locks and saves")
  Rel(sch, db, "Reads commitments")
  Rel(enq, db, "Job rows")
  Rel(auth, pas, "Routes")
  Rel(auth, chk, "Routes")
  Rel(auth, stf, "Routes")
  Rel(auth, ins, "Routes")
  Rel(stf, sch, "Free or busy?")
  Rel(chk, db, "Codes, check-ins")
  Rel(pas, db, "Records, link hashes")
  Rel(ins, db, "Outcomes, proposals")
```
