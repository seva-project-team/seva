# ADR-024: Compute Insights from stored records, never by a model

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-INS-001, REQ-INS-002

**In plain words.** Every number on a chart is counted by code from saved records, and tapping it shows those records. An AI may write a summary, but never invents a number.

## Context

Simple Insights charts are the second priority after M1. Reports used for credit and donors must be accurate.

## Decision

First charts: fill rate, show-up rate, verified hours by month, pending Decisions. Each is a deterministic query over stored evidence with drill-down to records. Report narratives may be drafted by a model but are grounded in these numbers. Maps, the volunteer funnel and the platform pipeline are parked until after a pilot.

## Alternatives considered

- **Model-generated dashboards.** Numbers could be wrong and unverifiable.

## Consequences

- Good: Trustworthy numbers, easy to test.
- Cost: Fewer charts at first.
