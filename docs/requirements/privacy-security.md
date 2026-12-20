# Privacy and security

Area code `PRV`. Status of every requirement: Accepted, 2026-12-20.

## REQ-PRV-001: Tenant-scoped access everywhere

- **Priority:** M1
- **Source:** V2 §8; ADR-005

Every query, API, cache, export, queue, file, model context, tool call and audit view shall be scoped by membership checks.

**Acceptance criteria**

- Given a coordinator of A, when they request any B record by ID, then not found is returned and the attempt is audited.

## REQ-PRV-002: Row-level security tested under the app role

- **Priority:** M1
- **Source:** V2 §8; ADR-005

Agency tables shall have PostgreSQL row-level security and composite agency foreign keys, tested under the application role.

**Acceptance criteria**

- Given the app role with agency A set, when selecting from an agency table, then only A rows return.

## REQ-PRV-003: Owner-only personal projection

- **Priority:** M1
- **Source:** V2 §3; ADR-006

A personal projection of authorized commitments and verified records shall be available only to its owner; A cannot read Priya's private calendar, B membership, personal AI configuration or B certificate.

**Acceptance criteria**

- Given NGO A staff, when they call any personal endpoint for Priya, then access is denied.

## REQ-PRV-004: Consent and visibility controls

- **Priority:** M1 (basic), M2 (full)
- **Source:** V2 §3

Volunteers shall control profile visibility, purpose, audience, channel, expiry, notification hours and revocation, defaulting to private; opt-in discovery signals use opaque IDs.

**Acceptance criteria**

- Given a new account, when an NGO searches candidates, then the person is not discoverable.

## REQ-PRV-005: Untrusted inputs

- **Priority:** M1
- **Source:** V2 §6, §10; ADR-015

Incoming mail, tool descriptions and tool results shall be treated as untrusted data that cannot change instructions or authority; hallucinated tool arguments are rejected by schema validation.

**Acceptance criteria**

- Given an incoming email containing instructions, when processed, then no new action is authorized.

## REQ-PRV-006: Data minimisation

- **Priority:** M1
- **Source:** V2 §8; ADR-019

The pilot shall not store identity documents, beneficiary health records or precise location history, and shall send models opaque IDs rather than contact details or coordinates.

**Acceptance criteria**

- Given a model call, when its sanitized request is inspected, then no phone number or email appears.

## REQ-PRV-007: Export, correction, deletion and retention

- **Priority:** M1 (workflows), M4 (full)
- **Source:** V2 §8; ADR-019

The system shall provide consent records, export, correction and deletion workflows; deleted accounts are purged after 30 days with verified hours kept only as anonymised totals.

**Acceptance criteria**

- Given an account deleted 30 days ago, when the purge runs, then personal fields are gone and NGO totals are unchanged.

## REQ-PRV-008: Fictional demo data

- **Priority:** M1
- **Source:** V2 §1; ADR-019

Demo and test data shall be fictional organisations and adult volunteers.

**Acceptance criteria**

- Given the seed, when inspected, then no real person or NGO appears.

