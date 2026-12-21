# C4 level 3: worker components

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
C4Component
  title Worker container components
  Container_Boundary(w, "Worker") {
    Component(job, "Job runner", "Loop", "Claims due jobs by lease, bounded backoff, dead-letter review")
    Component(mgr, "Manager", "Agent", "Owns the desired state, builds the task graph, detects stalls, proposes Manager suggestions")
    Component(pa, "Personal agents", "Agent", "One per volunteer; recommend-only by default")
    Component(lanes, "Lanes", "Agents", "Recruitment, Messages, Scheduling, Meetings, Attendance, Impact, Resources; shared lifecycle")
    Component(brk, "Matching broker", "Service", "Routes typed events with opaque IDs")
    Component(aig, "AI gateway", "Service", "Resolves model and effort; enforces budgets")
    Component(stw, "Steward", "Policy engine", "Allow, deny or ask for every side effect; rechecks just before acting")
    Component(pad, "Provider adapters", "Adapters", "Lantern and Banyan simulators, then real providers")
    Component(out, "Outbox dispatcher", "Service", "Sends once per key; reconciles webhooks")
    Component(con, "Connectors and MCP", "Adapters", "Manifests, adapters, allowlisted MCP tools")
    Component(skh, "Skills and hooks", "Library + pipeline", "Versioned message playbooks; before, after and event hooks")
    Component(lrn, "Learning lane", "Agent", "Bounded self-learning against the outcome simulator")
  }
  System_Ext(ext, "External systems", "Simulated in demo")
  Rel(job, mgr, "Wakes due tasks")
  Rel(job, pa, "Wakes due tasks")
  Rel(mgr, lanes, "Assigns lane tasks")
  Rel(pa, brk, "Proposals")
  Rel(brk, lanes, "Typed events")
  Rel(lanes, aig, "Drafts, interpretation")
  Rel(lanes, stw, "Every action")
  Rel(brk, stw, "Every action")
  Rel(aig, pad, "Calls")
  Rel(stw, out, "Allowed actions only")
  Rel(out, con, "Dispatch")
  Rel(pad, ext, "HTTPS")
  Rel(con, ext, "HTTPS, MCP")
  Rel(lanes, skh, "Skill, then hooks")
  Rel(skh, stw, "First before-hook")
  Rel(lrn, skh, "Proposes new versions")
```
