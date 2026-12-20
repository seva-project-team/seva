# ADR-006: Check cross-NGO conflicts only through a restricted scheduling service

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-SCH-003, REQ-SCH-004, REQ-PRV-003

**In plain words.** Only one small module may look at all of a volunteer's commitments. Asked about a time slot, it says 'free' or 'busy' and nothing else, like a receptionist who will not tell you where someone is.

## Context

NGO B must not confirm a placement that overlaps one at NGO A, but must not learn about A or why the volunteer declined. NGOs must not be able to probe a volunteer's calendar by asking about many slots.

## Decision

A Scheduling service runs with special database rights over commitments. It accepts (volunteer, exact shift interval, travel buffer) only from the Commitments service during apply, offer and accept, and returns a boolean. It is rate-limited per agency and volunteer, and only for opportunities the volunteer applied to or was offered. The volunteer's own screen may show which commitment clashes, because it is their data.

## Alternatives considered

- **Let each NGO query the volunteer's full calendar.** Leaks other memberships and private time.
- **Check overlaps only in the volunteer's browser.** Easily bypassed and cannot protect against two simultaneous acceptances.

## Consequences

- Good: Private conflict handling with a tiny, auditable surface.
- Good: A single place for half-open intervals, time zones and travel buffers.
- Cost: A privileged module must be reviewed with extra care.
- Cost: NGO staff see less, so they rely on the reschedule flow rather than explanations.
