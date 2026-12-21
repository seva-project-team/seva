# Agency workspace and lifecycle

Area code `NGO`. Status of every requirement: Accepted, 2026-12-20.

## REQ-NGO-001: Agency registration wizard

- **Priority:** M1 (basic), M2 (full)
- **Source:** V2 §4

The system shall provide a resumable wizard for agency identity, responsible administrator, region, language, time zone, verification evidence, membership policy, data policy, delegated actions, optional integrations and a test workflow, supporting NGOs, trusts, NSS units, foundations, community groups and custom types.

**Acceptance criteria**

- Given an admin closes the wizard halfway, when they return, then it resumes at the same step.

## REQ-NGO-002: Agency state machine

- **Priority:** M1
- **Source:** V2 §4; ADR-017

The system shall persist agency states draft, submitted, needs correction, verified, active, suspended, offboarding, archived and deletion pending, recording evidence, actor, version and reason for each transition.

**Acceptance criteria**

- Given an agency is submitted, when the reviewer asks for correction, then the state is needs correction with the reason recorded.

## REQ-NGO-003: Manual verification, simulated in demo

- **Priority:** M1
- **Source:** V2 §4; ADR-017

The system shall require a platform reviewer to verify an agency before it can publish, label demo verification as simulated, and never let simulated verification activate a real production tenant.

**Acceptance criteria**

- Given an unverified agency, when it tries to publish, then publishing is refused.
- Given SEVA_ENV=production, when simulated verification is attempted, then it is refused.

## REQ-NGO-004: Suspension and resumption

- **Priority:** M2
- **Source:** V2 §4

The system shall stop all new side effects, including scheduled retries, for a suspended agency, and on resumption re-evaluate deadlines, permissions and stale work.

**Acceptance criteria**

- Given an agency with queued invitations, when it is suspended, then no invitation is sent.

## REQ-NGO-005: Members, roles and offboarding

- **Priority:** M2 (members), M4 (offboarding)
- **Source:** V2 §4

The system shall support invitations, removal, role changes, verified ownership transfer and reactivation, prevent removal of the last administrator, and offboard by freezing writes, inventorying commitments, revoking grants and webhooks, exporting authorized records and purging eligible data on schedule.

**Acceptance criteria**

- Given one admin remains, when they try to remove themselves, then it is refused.

## REQ-NGO-006: NGO discovery agent

- **Priority:** Next (planned 2026-12-20, simulated)
- **Source:** Project decision 2026-12-20; ADR-025, ADR-031

The system shall find NGOs from public sources, draft personal invites that a platform admin approves before first contact, keep a do-not-contact list, and pre-fill onboarding on acceptance.

**Acceptance criteria**

- Given a drafted invite, when no admin has approved it, then nothing is sent.
- Given an NGO declines, when the agent runs again, then that NGO is never contacted.

## REQ-NGO-007: Agency switch clears context

- **Priority:** M1
- **Source:** V2 §4

The system shall clear cached screens, searches and assistant state when a user switches agency.

**Acceptance criteria**

- Given Kiran viewed B's roster, when he switches to another agency, then no B data remains in the page or cache.


## REQ-NGO-008: Staffing board for each shift

- **Priority:** M2
- **Source:** Siri Sanicum, 2026-12-20; ADR-024

The system shall show NGO staff, for each shift, the coordinator, the people at each stage (applied, invited, waitlist, confirmed, checked in, hours verified), seats filled against seats needed, and a suggested next step for each gap, without revealing why any volunteer is unavailable.

**Acceptance criteria**

- Given a shift with 4 seats, 1 confirmed, 1 invited, 1 applied and 1 on the waitlist, when a coordinator opens it, then the board shows each count, 3 open seats, and next steps to offer the applicant and the waitlisted person.
- Given a volunteer's acceptance was refused because of a clash at another NGO, when this NGO opens the board, then that volunteer shows only as invited, with no reason.
- Given the shift has started, when confirmed people have no attendance yet, then the next step is to record attendance.

## REQ-NGO-009: NGO-to-NGO network

- **Priority:** Next (planned 2026-12-20)
- **Source:** Siri Sanicum, 2026-12-20; ADR-031

The system shall let two verified agencies connect by mutual consent to see each other's public profile and published opportunities and to co-host an activity, without sharing volunteers, rosters or any private record, and shall let either side disconnect at any time.

**Acceptance criteria**

- Given NGO A requests a connection with NGO B, when B has not accepted, then neither sees anything beyond the public marketplace.
- Given A and B are connected, when A's coordinator opens B's profile, then no B volunteer, roster or record is visible.
- Given either NGO disconnects, when the other reloads, then the connection and any pending co-hosting invite are gone.
