# ADR-005: Isolate NGOs with agency keys and PostgreSQL row-level security

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-PRV-001, REQ-PRV-002

**In plain words.** Every NGO's rows are labelled with that NGO's ID, and the database itself refuses to show rows with the wrong label, even if our code asks by mistake.

## Context

Privacy and isolation is the top quality goal. Checks only in application code can be forgotten in one query. V2 asks for row-level security where practical, tested under the real application role.

## Decision

Every agency table has agency_id. The API connects as a non-owner role and sets the current user and agency on each connection; RLS policies filter every agency table. Related agency rows use composite foreign keys that include agency_id. Migrations run as the owner role. Tests run as the application role and include denied cross-tenant IDs.

## Alternatives considered

- **A separate database or schema per NGO.** Strong isolation, but heavy to migrate and impossible to combine for a volunteer's own cross-NGO view.
- **Application-level checks only.** One missed WHERE clause leaks data.

## Consequences

- Good: Defence in depth: API checks, RLS and keys must all fail before data leaks.
- Good: Easy to prove in tests.
- Cost: Every connection must set its context correctly; a pooled connection must be reset.
- Cost: RLS policies add some query cost and need careful indexing.
