# ADR-026: Keep requirements, architecture and ADRs as markdown in the repository

- Status: Accepted
- Date: 2026-12-20
- Requirements: All

**In plain words.** The design lives next to the code in docs/, changes only through pull requests, and every test and ADR points to the requirements it covers.

## Context

The project lead asked for all design documents under docs/architecture and requirements under docs/requirements before implementation, replacing the V2 master prompt as the source of truth.

## Decision

docs/requirements/ holds one file per area with stable IDs (REQ-AREA-NNN), 'shall' statements, priority and Given/When/Then acceptance criteria. docs/architecture/ holds the arc42 document, C4 diagrams as Mermaid sources and one file per ADR. Tests name the REQ IDs they cover; a script in CI builds a traceability matrix. The Claude Doc is the readable copy; the repository is authoritative.

## Alternatives considered

- **Requirements in GitHub Issues.** Issues track work well but are hard to version and review as a whole.
- **A wiki.** Drifts away from the code and is not reviewed with pull requests.

## Consequences

- Good: Design and code change together and are reviewed together.
- Cost: Two copies (repo and Claude Doc) must be kept in step.
