# ADR-001: Build a modular monolith with three runtime roles

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-OPS-001, REQ-OPS-002

**In plain words.** We keep all of Seva in one codebase, split into clear modules, and run it as a web app, an API and a worker. It is like one building with separate rooms instead of a campus of separate buildings.

## Context

The team is small and has one academic year. V2 asks for a web app, an API, a background worker and a database, and for domain logic that stays independent of orchestration, models and vendors. Microservices would add network calls, deployments and failure modes that the team would spend its time on instead of the product.

## Decision

One Python codebase with modules for identity, agency workspace, marketplace, commitments, scheduling, agents (Manager, lanes, Steward, broker, personal agents), AI gateway and connectors. It runs as three processes: the React web app (served as static files), the FastAPI API and the worker. Modules talk through function calls and database records, never through each other's tables directly.

## Alternatives considered

- **Microservices (one service per area).** Too many moving parts for a student team; distributed transactions would make the no-double-booking rule much harder.
- **A single process doing API and background work.** Background work would stop when the web server restarts and would compete with user requests.

## Consequences

- Good: One repository, one test suite, one deploy pipeline.
- Good: Transactions across modules are ordinary database transactions.
- Cost: Module boundaries must be enforced by review and import rules, not by the network.
- Cost: Scaling is per role (more workers), not per module.
