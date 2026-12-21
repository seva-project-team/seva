# Insights and metrics

Area code `INS`. Status of every requirement: Accepted, 2026-12-20.

## REQ-INS-001: First Insights charts

- **Priority:** First after M1
- **Source:** Project decision 2026-12-20; ADR-024

Coordinators and NGO admins shall see fill rate, show-up rate, verified hours by month and pending Decisions.

**Acceptance criteria**

- Given 48 of 50 confirmed, when Insights opens, then fill rate shows 96% for that activity.

## REQ-INS-002: Numbers from records only

- **Priority:** First after M1
- **Source:** ADR-024

Every chart number shall be computed by code from stored records, with drill-down to those records; models may write narrative only, grounded in those numbers.

**Acceptance criteria**

- Given a chart value, when tapped, then the underlying records are listed and their count matches.

## REQ-INS-003: Maps and pipeline analytics

- **Priority:** Next (planned 2026-12-20; was parked until after a pilot)
- **Source:** Project decision 2026-12-20; ADR-031

The system shall add coverage and need maps, the volunteer funnel and the NGO pipeline to Insights after the marketplace map (REQ-MKT-007), and social share cards come with REQ-PAS-006; any map shows volunteers only aggregated by area, with fewer than 10 shown as 'fewer than 10'.

**Acceptance criteria**

- Given an area with 6 volunteers, when the coverage map is built, then it shows 'fewer than 10'.

