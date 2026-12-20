# Identity, accounts and roles

Area code `IDN`. Status of every requirement: Accepted, 2026-12-20.

## REQ-IDN-001: One identity across NGOs

- **Priority:** M1
- **Source:** V2 §3 Identity; ADR-004

The system shall give each person one verified User with one private VolunteerProfile and zero or more Memberships, one per agency.

**Acceptance criteria**

- Given Priya has an account, when she joins NGO A and NGO B, then one User has two active Memberships and no second account exists.
- Given two people share a name, when either signs up, then the accounts are never merged.

## REQ-IDN-002: Signup without an NGO

- **Priority:** M1
- **Source:** V2 §2.2, §3; scenario D

The system shall let a person sign up, build a profile and discover public opportunities without belonging to any agency.

**Acceptance criteria**

- Given a new visitor, when they sign up with a phone number, then they reach My space with zero memberships and can search opportunities.

## REQ-IDN-003: Verified invitation linking

- **Priority:** M1
- **Source:** V2 §3 Identity

The system shall link an agency invitation to a person only after the person proves ownership of the invited phone number or email.

**Acceptance criteria**

- Given NGO B invites a phone number, when someone signs in without verifying that number, then no Membership is created.
- Given the owner verifies the number, when they accept, then the invitation links to their existing User.

## REQ-IDN-004: Phone sign-in and secure sessions

- **Priority:** M1
- **Source:** V2 §8; ADR-023

The system shall support sign-in by phone number and one-time code (email optional), signed HTTP-only expiring session cookies, rate limiting, and MFA for agency and platform administrators.

**Acceptance criteria**

- Given five wrong codes in a row, when a sixth attempt is made, then it is rate limited.
- Given an admin with MFA on, when they sign in, then a second factor is required.

## REQ-IDN-005: Demo identities never in production

- **Priority:** M1
- **Source:** V2 §2.1; ADR-023

The system shall enable the demo seed and role switcher only when SEVA_ENV is demo, development or test.

**Acceptance criteria**

- Given SEVA_ENV=production, when the demo login endpoint is called, then it does not exist (404).

## REQ-IDN-006: Membership lifecycle

- **Priority:** M2
- **Source:** V2 §3 Identity

The system shall model Membership states requested, invited, active, suspended, left and removed, with following kept separate, and roles scoped to the agency.

**Acceptance criteria**

- Given Priya leaves NGO A, when she opens My NGOs, then B is still active and her verified A history remains.
- Given Priya leaves A, when A has her future commitments, then they are reconciled and affected people notified under existing consent.

## REQ-IDN-007: Guests and event-only participation

- **Priority:** M2
- **Source:** V2 §3 Identity

The system shall distinguish joining an event from joining an organisation, store a minimal participation relationship for one-time guests, and never grant member or admin access through a guest application.

**Acceptance criteria**

- Given a guest applies to an open event, when accepted, then they have no Membership and see no members-only content.

## REQ-IDN-008: Personal and admin modes

- **Priority:** M1
- **Source:** V2 §3 Personal workspace

The system shall keep personal and administrative modes visibly distinct for dual-role users and shall not require switching organisation to view personal commitments.

**Acceptance criteria**

- Given Kiran volunteers at A and coordinates B, when he switches to Admin: NGO B, then the header and menu change and no personal data of others appears.

