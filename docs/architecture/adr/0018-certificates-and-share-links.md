# ADR-018: NGOs own their certificates; volunteers own their share links

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-PAS-001, REQ-PAS-002, REQ-PAS-003

**In plain words.** Only the NGO that issued a certificate can withdraw it. Only the volunteer decides who sees their record, through links that expire and can be switched off.

## Context

The passport is the first priority after M1. Records must stay honest when NGOs correct hours or leave Seva, and must not expose contact details.

## Decision

Each NGO issues and revokes only its own Credentials. ServiceRecords keep issuer, attendance reference, verified minutes, correction lineage and status. Disputed or revoked credit is excluded from totals, and hours are deduplicated. Volunteers create expiring, revocable ShareGrants with optional QR verification that show minimal fields (name, NGO, hours, date, status) and no contact information. Issuer offboarding shows the true issuer status.

## Alternatives considered

- **Platform-issued certificates.** Seva cannot vouch for service it did not observe.
- **Permanent public profiles.** Over-shares and cannot be withdrawn.

## Consequences

- Good: Trust stays with the party that saw the work.
- Good: Volunteers control their own data.
- Cost: A revoked certificate can surprise a volunteer; the UI must explain it.
