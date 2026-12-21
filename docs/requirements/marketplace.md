# Marketplace and matching

Area code `MKT`. Status of every requirement: Accepted, 2026-12-20.

## REQ-MKT-001: Publish allowlisted opportunity fields

- **Priority:** M1
- **Source:** V2 §3 Identity and data contracts

The system shall publish only allowlisted opportunity fields from active verified agencies, keeping meeting URLs, private venues and participant lists restricted.

**Acceptance criteria**

- Given a published opportunity, when a visitor opens it, then they see area-level location and no meeting link or roster.

## REQ-MKT-002: Discovery and search

- **Priority:** M1 (list), M2 (filters)
- **Source:** V2 §3 Personal workspace

The system shall let people search and filter opportunities by nearby or remote, date, time, language, skill, cause and accessibility, with a location-free list, and show organiser, verification status, role, hours, commitment, eligibility, remaining capacity and why it was suggested.

**Acceptance criteria**

- Given a volunteer shares no location, when they search, then the list still works with remote and text filters.

## REQ-MKT-003: Broker matching without pooled rosters

- **Priority:** M2
- **Source:** V2 §7 Personal agent and broker; ADR-007

The system shall broker matches using opaque IDs, filtering on hard eligibility, allowed discovery, availability, language, capacity and distance, and ranking with explainable factors, without exposing any agency's roster to another.

**Acceptance criteria**

- Given NGO A publishes, when the broker proposes Priya, then A receives an opaque candidate signal only if Priya allowed discovery.
- Given Priya has a confirmed place at NGO A that overlaps NGO B's shift, when B asks for suggestions, then Priya is left out and nothing B can read says why.
- Given the same people, shift and matching weights, when the broker ranks twice (in any input order), then the order and scores are identical.
- Given a suggestion, when a coordinator reads it, then it lists the factors that ranked the person (skills, own volunteer, cause, language, nearby, not asked recently) with each factor's share of the score.
- Given one person's profile data is malformed, when the broker ranks, then that person is skipped and everyone else is still ranked.

## REQ-MKT-004: Contact frequency and no repeat invitations

- **Priority:** M2
- **Source:** V2 §7

The system shall enforce contact frequency limits across agencies and never send the same invitation twice.

**Acceptance criteria**

- Given Priya received an invitation for shift S, when recruitment reruns, then no second invitation for S is sent.

## REQ-MKT-005: Show before share, save, follow, report

- **Priority:** M2
- **Source:** V2 §3 Personal workspace

The system shall show exactly what an agency will receive before an application, support save, dismiss, follow, apply and withdraw, and allow reporting and blocking an organisation.

**Acceptance criteria**

- Given Priya applies, when she reviews the application, then the exact fields shared with that NGO are listed.

## REQ-MKT-006: Opportunity lifecycle

- **Priority:** M1
- **Source:** V2 §3

The system shall model opportunity states draft, published, full or waitlisted, closed, completed and cancelled, and recheck eligibility when opening, applying and accepting.

**Acceptance criteria**

- Given an opportunity becomes full, when another person applies, then they are waitlisted.


## REQ-MKT-007: Marketplace map

- **Priority:** Next (planned 2026-12-20)
- **Source:** Siri Sanicum, 2026-12-20; ADR-031

The system shall show published opportunities on a map placed at the venue's area (taluk), never at a precise private address, aggregate any volunteer count by taluk with fewer than 10 shown as "fewer than 10", load no visitor-tracking map service, and offer the same results as a list.

**Acceptance criteria**

- Given a published opportunity, when the map is shown, then its marker sits at its taluk and opens the same card as the list.
- Given a taluk with 6 volunteers, when counts are shown, then it reads "fewer than 10".
- Given the map tiles cannot load, when a visitor opens the marketplace, then the list view still works.
