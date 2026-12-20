# ADR-009: Give every lane the same seven-step lifecycle and task contract

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-AGT-003

**In plain words.** Every worker lane follows the same recipe: look, plan, get permission, do, check, fix up, report. Learning one lane teaches you all of them.

## Context

Recruitment, messages, scheduling, meetings, resources, attendance and impact all need retries, waiting, validation and reporting. Writing each differently would multiply bugs.

## Decision

Lanes share a typed task contract (agency ID, event ID, run ID, lane, objective, dependencies, status, attempt, deadline, next wake-up, policy and configuration versions, action key, evidence, errors) and the lifecycle observe, plan, authorize, execute, validate, reconcile, report. States: waiting for participant, waiting for provider, waiting for human, retry scheduled, paused, completed, failed, cancelled. Validation uses independent provider evidence or authoritative domain records.

## Alternatives considered

- **Free-form functions per lane.** Fast to start, but inconsistent retries and reporting.
- **One giant lane that does everything.** Impossible to pause, permission or test one part.

## Consequences

- Good: Uniform activity log and Agent activity screen.
- Good: New lanes are cheap to add.
- Cost: Simple lanes carry some ceremony.
