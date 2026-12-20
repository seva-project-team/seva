# ADR-008: Let the Manager own the desired state and a dependency graph

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AGT-001, REQ-AGT-002

**In plain words.** The Manager keeps the goal (for example 50 people, 5 leads, by Saturday) and keeps comparing it with what has actually happened, like a thermostat that keeps checking the temperature.

## Context

Coordinators state goals, not scripts. Work must adapt to cancellations, survive restarts and stop at limits.

## Decision

A WorkflowRun stores the objective, deadline and limits. The Manager builds a dependency graph of LaneTasks, runs independent tasks concurrently, schedules follow-ups, detects stalls and escalates only unresolved decisions. It rejects cyclic plans and enforces per-run time, step, retry and cost limits. It never invents availability, credentials, bookings or results: progress is read from stored records.

## Alternatives considered

- **A fixed script per event type.** Breaks on the first cancellation or unusual request.
- **A free-running language-model agent loop.** Unpredictable, hard to test, and could take unauthorized actions.

## Consequences

- Good: Restarts are safe: the Manager re-reads state and continues.
- Good: Counts on screen always come from evidence.
- Cost: Desired-state comparison must be written carefully per goal type.
- Cost: Stall detection thresholds need tuning per NGO.
