# ADR-004: Use one volunteer-first identity with many memberships

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-IDN-001, REQ-IDN-002, REQ-IDN-003

**In plain words.** A person has one Seva account that belongs to them, not to any NGO. Joining an NGO adds a membership card to their wallet; it does not create a new copy of the person.

## Context

The first draft (V1) stored volunteers inside each agency. V2 introduces a personal workspace across NGOs, and some V2 sections still describe agency-first flows. The project lead decided that volunteer-first identity wins wherever V2 conflicts.

## Decision

Tables: User (one verified identity), VolunteerProfile (private, owned by the user), Membership (user, agency, role, state). Roles are scoped to the agency. Personal settings live apart from tenant data. Invitations link to a person only after they prove ownership of the phone or email. Accounts are never merged on a matching name or unverified email.

## Alternatives considered

- **Agency-owned volunteer records (the V1 draft).** Breaks the core promise of one identity and one calendar across NGOs.
- **A shared 'all volunteers' tenant.** Pools private data in one place every NGO could reach through a bug; V2 forbids it.

## Consequences

- Good: A volunteer can leave one NGO and keep the others and their history.
- Good: Cross-NGO verified hours become a simple query over the owner's records.
- Cost: The V1 tables (Volunteer, Invitation, Event) must be migrated to the V2 model.
- Cost: Every NGO screen must fetch shared profile fields through consent checks.
