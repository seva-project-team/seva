# C4 level 1: system context

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
C4Context
  title Seva system context
  Person(vol, "Volunteer", "Finds work, applies, owns hours and shares")
  Person(coord, "NGO coordinator", "States goals, answers Decisions, verifies attendance")
  Person(admin, "NGO admin", "Members, budgets, what agents may do")
  Person(rev, "Platform reviewer", "Verifies NGOs, keeps the service healthy")
  Person(vis, "Public visitor", "Browses published opportunities")
  Person(viewer, "Share-link viewer", "College or employer checking a share link")
  System(seva, "Seva", "Volunteer management for NGOs: one volunteer identity, isolated NGO workspaces, agents that act only within delegated authority")
  System_Ext(ai, "AI model providers", "Any provider through adapters; simulated in demo")
  System_Ext(msg, "Messaging and mail", "WhatsApp, SMS, email; simulated in demo")
  System_Ext(cal, "Calendar and meetings", "Google, Microsoft, Zoom; simulated in demo")
  System_Ext(mcp, "MCP tools and APIs", "Allowlisted tools only; results untrusted")
  Rel(vol, seva, "Uses", "HTTPS")
  Rel(coord, seva, "Uses", "HTTPS")
  Rel(admin, seva, "Configures", "HTTPS")
  Rel(rev, seva, "Reviews", "HTTPS")
  Rel(vis, seva, "Searches", "HTTPS")
  Rel(viewer, seva, "Verifies a record", "HTTPS")
  Rel(seva, ai, "Generates drafts", "Adapter")
  Rel(seva, msg, "Sends messages", "Connector")
  Rel(seva, cal, "Books, checks free/busy", "Connector")
  Rel(seva, mcp, "Calls approved tools", "MCP")
```
