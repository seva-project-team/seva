# Agents: Manager, lanes, Steward, personal agents

Area code `AGT`. Status of every requirement: Accepted, 2026-12-20.

## REQ-AGT-001: Durable background goal

- **Priority:** M1
- **Source:** V2 §1, §2.4; ADR-003, ADR-008

The system shall run an agency goal as a durable workflow with a Manager that persists the desired state and continues while the browser is closed and across worker restarts.

**Acceptance criteria**

- Given a queued run, when the browser is closed and the worker restarts, then the run continues from stored state.

## REQ-AGT-002: Manager planning limits

- **Priority:** M2
- **Source:** V2 §7 Agency operations

The Manager shall build a dependency graph, run independent tasks concurrently, detect stalls, adapt to cancellations, reject cyclic plans, enforce per-run time, step, retry and cost limits, and never invent availability, credentials, bookings or results.

**Acceptance criteria**

- Given a plan with a cycle, when the Manager validates it, then the plan is rejected.

## REQ-AGT-003: Shared lane lifecycle

- **Priority:** M1
- **Source:** V2 §7; ADR-009

Every lane shall follow observe, plan, authorize, execute, validate, reconcile, report, persisting the task contract fields and the waiting, retry, paused, completed, failed and cancelled states.

**Acceptance criteria**

- Given a lane waiting for a provider, when the activity screen is opened, then the current step, next wake-up, retries and evidence are shown.

## REQ-AGT-004: Steward verdict on every side effect

- **Priority:** M1
- **Source:** V2 §7; ADR-010

The Steward shall evaluate every side effect and return allow, deny or ask with a reason and rule version; it cannot grant itself privileges and a model cannot override a denial.

**Acceptance criteria**

- Given a lane proposes an action outside policy, when evaluated, then the verdict is deny or ask and nothing is sent.

## REQ-AGT-005: Recheck before acting

- **Priority:** M1
- **Source:** V2 §7

The Steward shall recheck policy, tenant state, consent and resource version immediately before each side effect.

**Acceptance criteria**

- Given an allowed invitation, when consent is revoked before dispatch, then the invitation is not sent.

## REQ-AGT-006: Bound human decisions

- **Priority:** M1
- **Source:** V2 §3 Decisions, §7; scenario A

A human decision shall bind to the exact action, audience, parameters, expiry and version; changed scope invalidates it; a one-time decision never becomes a permanent policy; unrelated work continues while it waits.

**Acceptance criteria**

- Given a Decision approved for one audience, when the audience changes, then a new Decision is required.
- Given a pending Decision, when other lanes have work, then they continue.

## REQ-AGT-007: Typed events between workspaces

- **Priority:** M2
- **Source:** V2 §7; ADR-007

Personal agents, the broker and agency lanes shall exchange versioned typed events with authenticated senders and validated schemas, and no agent shall read another workspace's memory or credentials.

**Acceptance criteria**

- Given an event with an unknown schema version, when received, then it is rejected and logged.

## REQ-AGT-008: Personal agent recommend-only default

- **Priority:** M2
- **Source:** V2 §7; ADR-011

Each volunteer shall have a logical personal agent with separate memory, tools, budget and authorization that only recommends by default; draft and submit-within-rules levels require explicit consent; it shall never accept a commitment for the volunteer.

**Acceptance criteria**

- Given default settings, when a matching opportunity is published, then the volunteer gets a suggestion and no application is submitted.
- Given any setting, when an offer arrives, then acceptance waits for the volunteer.

## REQ-AGT-009: Consent revocation stops queued work

- **Priority:** M2 (M4 for scenario E)
- **Source:** V2 §7; scenario E

Revoking a personal agent's consent shall stop queued work and re-evaluate pending offers; a coordinator's request can never authorize a volunteer's commitment.

**Acceptance criteria**

- Given an auto-application is queued, when consent is revoked, then no application or message escapes.

## REQ-AGT-010: Manager suggestions

- **Priority:** M2
- **Source:** Project decision 2026-12-20; ADR-021

The Manager shall propose lane changes with evidence; the Steward shall check them first; the lane owner shall accept, edit or dismiss; accepted changes become a new reversible version; accept, edit and dismiss rates shall be tracked per lane.

**Acceptance criteria**

- Given a suggestion that breaks policy, when checked, then the owner never sees it and the reason is logged.
- Given an owner accepts, when the lane next runs, then it uses the new version and the accept rate updates.

## REQ-AGT-011: Agency lanes

- **Priority:** M1 (recruitment, messages, attendance), M2 (rest)
- **Source:** V2 §7

The system shall provide recruitment, communications, scheduling, online activities, resources, attendance and feedback-and-impact lanes as specified in V2 §7, with payments disabled in the pilot.

**Acceptance criteria**

- Given a proposed time from the scheduling lane, when no booking evidence exists, then it is not shown as confirmed.

## REQ-AGT-012: Learning lane (stretch)

- **Priority:** M3 to M4 (detailed in learning.md, REQ-LRN-001 to REQ-LRN-010)
- **Source:** V2 §7

A learning lane shall propose versioned improvements from observed failures, replay them against held-out scenarios and reject regressions, never expanding authority, modifying production code or training across agencies.

**Acceptance criteria**

- Given a proposal that regresses a held-out case, when evaluated, then it is rejected.

