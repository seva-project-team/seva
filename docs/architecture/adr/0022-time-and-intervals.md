# ADR-022: Store times in UTC as half-open intervals

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-SCH-005

**In plain words.** All times are saved in one world clock (UTC) and shown in Indian time. A shift from 9 to 11 includes 9:00 but not 11:00, so back-to-back shifts never clash.

## Context

Overlap checks, recurring shifts and reminders break easily with mixed time zones or inclusive end times.

## Decision

Timestamps are stored in UTC and displayed in Asia/Kolkata by default. Shifts are [start, end) intervals. Recurrence rules expand into occurrences. Travel buffers and weekly limits are applied by the Scheduling service. A simulated clock exists for demos and tests.

## Alternatives considered

- **Store local times.** Ambiguous across time zones and hard to compare.
- **Inclusive end times.** Back-to-back shifts would falsely conflict.

## Consequences

- Good: Correct overlap checks with simple maths.
- Cost: Every display needs conversion.
