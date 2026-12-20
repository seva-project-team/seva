# Scheduling and commitments

Area code `SCH`. Status of every requirement: Accepted, 2026-12-20.

## REQ-SCH-001: Application, offer and acceptance

- **Priority:** M1
- **Source:** V2 §3

The system shall model application states submitted, shortlisted, offered, accepted, declined, withdrawn, expired and waitlisted, persist every transition, and create a commitment only from a valid acceptance.

**Acceptance criteria**

- Given an offer, when Priya accepts, then a Commitment exists and the transition is stored with actor and time.

## REQ-SCH-002: Atomic capacity and single-use offers

- **Priority:** M1
- **Source:** V2 §3, §8

The system shall enforce atomic capacity checks, unique active registration and single consumption of offers, locking consistently for the same volunteer and shift capacity.

**Acceptance criteria**

- Given one seat left, when two sessions accept at the same moment, then exactly one succeeds and the other gets a clear refusal.

## REQ-SCH-003: Private cross-NGO overlap check

- **Priority:** M1
- **Source:** V2 §2.3; ADR-006

The system shall refuse a commitment that overlaps another of the same volunteer at any agency, using a restricted scheduling service that answers only free or busy.

**Acceptance criteria**

- Given Priya is committed to A on Saturday 9 to 11, when B tries to confirm her for 10 to 12, then it is refused.

## REQ-SCH-004: No disclosure to other NGOs

- **Priority:** M1
- **Source:** V2 §2.3, §3; ADR-006

The system shall ensure no agency query can enumerate a volunteer's other memberships or commitments, probe arbitrary intervals, or learn why a volunteer declined.

**Acceptance criteria**

- Given the refusal above, when B views the application, then it shows withdrawn or not available with no reason and no reference to A.
- Given B asks about many slots, when they are not slots Priya applied to or was offered, then no answer is given.

## REQ-SCH-005: Times and intervals

- **Priority:** M1
- **Source:** V2 §3; ADR-022

The system shall store times in UTC, display Asia/Kolkata by default, model half-open intervals, recurring occurrences, travel time and weekly limits.

**Acceptance criteria**

- Given a shift ending at 11:00 and another starting at 11:00, when both are accepted, then no conflict is reported.

## REQ-SCH-006: Combined personal calendar and reschedule

- **Priority:** M1
- **Source:** V2 §2.2, §3

The system shall show a volunteer one calendar across agencies with conflict indicators, offer alternative slots, and keep an old booking until a reschedule succeeds or offer explicit recovery.

**Acceptance criteria**

- Given Priya has A at 9 to 11 and B at 2 to 4, when she opens My calendar, then both appear; A's roster shows only A and B's only B.

## REQ-SCH-007: Cancellation and waitlist

- **Priority:** M1
- **Source:** V2 §3; scenario A

The system shall handle cancellation by freeing the seat and promoting from the waitlist or standby without overbooking.

**Acceptance criteria**

- Given a lead cancels, when the waitlist has an eligible lead, then one replacement is offered and confirmed count never exceeds capacity.

