# ADR-002: Use Python and FastAPI, React and TypeScript, and PostgreSQL

- Status: Accepted
- Date: 2026-12-20
- Requirements: REQ-OPS-001

**In plain words.** We pick tools the team already knows or can learn quickly, and that are widely used, well documented and free.

## Context

V2 recommends FastAPI, PostgreSQL with migrations, React with TypeScript, a background worker and Docker Compose. The drafted code already uses Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic and psycopg, with pinned versions and a uv lockfile.

## Decision

Backend: Python 3.13, FastAPI, SQLAlchemy 2, Alembic migrations, Pydantic settings, pytest and ruff. Frontend: React with TypeScript, built as an installable PWA. Database: PostgreSQL. Local runs: Docker Compose with one documented start command. Dependencies are pinned and lockfiles are committed.

## Alternatives considered

- **Django with server-rendered pages.** Strong admin tools, but a phone-first PWA with offline check-in fits a separate React client better.
- **Node.js for the backend.** The team is stronger in Python, and Python has better tooling for the data and AI parts.

## Consequences

- Good: Free, well-documented tools with large communities.
- Good: Typed models on both sides (Pydantic and TypeScript) catch mistakes early.
- Cost: Two languages in one repository.
- Cost: The team must learn async patterns in FastAPI carefully.
