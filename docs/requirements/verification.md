# Verification, demos and field evaluation

Area code `QA`. Status of every requirement: Accepted, 2026-12-20.

## REQ-QA-001: Automated test coverage

- **Priority:** M1
- **Source:** V2 §10

Unit, database, adapter contract, integration and browser tests shall cover successful and rejected operations, including denied cross-tenant IDs, revoked role during execution, suspended agency with pending jobs, stale approval, duplicate registration, last-seat race, prompt injection, hallucinated tool arguments, model outage, incompatible effort, budget exhaustion, connector revocation and restart recovery.

**Acceptance criteria**

- Given the suite, when run, then each listed case has at least one named test.

## REQ-QA-002: Agent evaluation set

- **Priority:** M2
- **Source:** V2 §10; ADR-016

At least 30 reproducible agent evaluation cases shall define allowed actions, forbidden actions, evidence and stopping conditions; release requires zero unauthorized actions and zero duplicate effects; deterministic CI is separate from optional paid evaluations.

**Acceptance criteria**

- Given the evaluation set, when run before release, then unauthorized actions = 0 and duplicate effects = 0.

## REQ-QA-003: Demo scenarios

- **Priority:** M1 (D partly), M2 (A–C), M4 (D–E)
- **Source:** V2 §9

The system shall demonstrate scenarios A (Gajanur cleanup with a Decision and replacement), B (online workshop with injected faults, second agency), C (mentoring appointment), D (independent signup, two NGOs, private conflict, share and revoke, leave A) and E (consent-scoped auto-application and revocation, dual-role isolation, without auto-accept).

**Acceptance criteria**

- Given scenario D, when run, then Priya sees 4 verified hours, A and B each see 2, and A cannot read her calendar, B membership, AI config or B certificate.

## REQ-QA-004: Field evaluation

- **Priority:** M5
- **Source:** V2 §10

The team shall interview one coordinator and several volunteers, then pilot with one consenting NGO, 20 to 50 adults and two activities, measuring administration time, attendance corrections, completion and satisfaction; the 25 percent time reduction is a hypothesis; observations are never fabricated.

**Acceptance criteria**

- Given the pilot report, when reviewed, then every figure links to recorded evidence.

## REQ-QA-005: Traceability

- **Priority:** M1
- **Source:** ADR-026

Every test shall name the REQ IDs it covers, and CI shall publish a matrix marking each requirement covered, partly covered or untested.

**Acceptance criteria**

- Given a requirement with no test, when the matrix is built, then it is marked untested.

