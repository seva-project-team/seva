# Dynamic view: skills and hook pipeline

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
flowchart LR
  EV[Event hook: typed event arrives, e.g. a cancellation] --> SK[Lane picks a skill by task, audience, language and channel]
  SK --> DR[Draft: AI gateway with the skill, or its template fallback]
  DR --> BH{Before hooks, fixed order: 1 Steward, 2 consent and quiet hours, 3 frequency, 4 redaction, 5 both languages}
  BH -- any check fails --> BL[Blocked or deferred; reason logged; nothing sent]
  BH -- all pass --> SD[Send via outbox, once per key]
  SD --> AH{After hooks: output matches skill, evidence recorded, activity log updated}
  AH -- check fails --> PZ[Lane paused; review item raised]
```
