# C4 level 2: containers

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
C4Container
  title Seva containers
  Person(vol, "Volunteer or visitor")
  Person(staff, "NGO staff")
  Person(rev, "Platform reviewer")
  System_Boundary(s, "Seva") {
    Container(web, "Web app", "React, TypeScript, PWA", "Phone-first screens in English and Kannada; personal and admin modes kept apart")
    Container(api, "API", "Python, FastAPI", "Sign-in, membership checks, commands, Settings; queues work as job rows")
    Container(wrk, "Worker", "Python process", "Manager, lanes, Steward, broker, personal agents; claims jobs by lease; dispatches the outbox")
    ContainerDb(db, "Database", "PostgreSQL", "All records with row-level security, job queue, outbox, audit log")
  }
  System_Ext(ext, "External systems", "AI providers, messaging, calendar, meetings, MCP servers; simulated in demo")
  Rel(vol, web, "Uses", "HTTPS")
  Rel(staff, web, "Uses", "HTTPS")
  Rel(rev, web, "Uses", "HTTPS")
  Rel(web, api, "Calls", "JSON over HTTPS")
  Rel(api, db, "Reads and writes", "SQL as app role, RLS on")
  Rel(wrk, db, "Claims jobs, writes outbox", "SQL")
  Rel(wrk, ext, "Calls through adapters", "HTTPS")
```
