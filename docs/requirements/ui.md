# User interface, languages and accessibility

Area code `UIX`. Status of every requirement: Accepted, 2026-12-20.

## REQ-UIX-001: Phone-first PWA

- **Priority:** M1
- **Source:** V2 §3; ADR-020

The web app shall be mobile-first and installable, with offline check-in that syncs later, readable typography, visible focus, 44 px touch targets and the calm green and neutral palette.

**Acceptance criteria**

- Given a 360 px wide screen, when any primary screen opens, then no horizontal scrolling is needed except in tables.

## REQ-UIX-002: English and Kannada

- **Priority:** M1
- **Source:** V2 §3; ADR-020

Every string shall come from English and Kannada translation files, with unreviewed Kannada strings flagged for native review.

**Acceptance criteria**

- Given the language is Kannada, when CI checks keys, then no key is missing.

## REQ-UIX-003: Accessible states

- **Priority:** M1
- **Source:** V2 §3

Every screen shall support keyboard and screen readers, text beside status icons, and loading, empty, error, denied, disconnected and offline states; dead controls are never shown as available.

**Acceptance criteria**

- Given a disconnected connector, when its action is shown, then it is disabled with the reason.

## REQ-UIX-004: Navigation per role

- **Priority:** M1
- **Source:** V2 §3; navigation mock

Navigation shall follow the approved mock: volunteer (Discover, My applications, My NGOs, My calendar, My assistant, Passport, Privacy), NGO staff (Home with goal composer, Activities, Decisions, People, Insights, Settings), platform reviewer (Verification queue, Agencies, Service health).

**Acceptance criteria**

- Given a volunteer with no memberships, when they open the app, then the volunteer menu shows and no admin items appear.

## REQ-UIX-005: Home, Activities, Agent activity, Decisions

- **Priority:** M1 (basic), M2 (full)
- **Source:** V2 §3

Agency screens shall provide the goal composer with editable extracted requirements, activity detail tabs (Overview, People, Schedule, Agent activity, Decisions, Report), lane detail with policy basis, provider, model, effort, connector, cost and timestamp, and Decision cards with what was tried, options, consequences and expiry.

**Acceptance criteria**

- Given a goal typed in Kannada, when parsed, then requirements are shown for inline editing before the run starts.

## REQ-UIX-006: Settings sections

- **Priority:** M1 (foundations)
- **Source:** V2 §3

Settings shall include Agency, Members and roles, AI providers, Models and effort, Connectors, Agent permissions, Notifications, Privacy and retention, Usage and budgets, Audit and Lifecycle, editable by role, showing inherited defaults and overrides, and every control shall change backend behaviour.

**Acceptance criteria**

- Given a coordinator, when they open AI providers, then fields are read-only.


## REQ-UIX-007: Front page explains the helpers in plain words

- **Priority:** M2
- **Source:** Project lead, 2026-12-20 (landing page update)

The front page shall show what Seva's AI helpers do for an NGO without jargon: a headline, an example activity feed of helper actions labelled as an example, three "How it works" steps (find and invite, sort out clashes, remind and follow up) and a line saying no helper acts without permission and every step is in an audit log, in English and Kannada.

**Acceptance criteria**

- Given a signed-out visitor, when they open the front page, then they see the headline, the labelled example feed, three steps and the trust line, and the page never uses the word "agentic".
