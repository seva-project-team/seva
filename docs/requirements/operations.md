# Deployment, operations and documentation

Area code `OPS`. Status of every requirement: Accepted, 2026-12-20.

## REQ-OPS-001: One-command local run

- **Priority:** M1
- **Source:** V2 §2.1; ADR-001, ADR-002

The repository shall provide a single documented start command, migrations, a repeatable seed and an example environment file.

**Acceptance criteria**

- Given a clean laptop with Docker, when the start command runs, then the demo opens at a documented local URL.

## REQ-OPS-002: CI pipeline

- **Priority:** M1
- **Source:** V2 §11

CI shall run formatting, type checks, migration checks, unit and integration tests, browser smoke tests, dependency checks and image builds.

**Acceptance criteria**

- Given a pull request, when CI runs, then all listed checks report.

## REQ-OPS-003: Simulators clearly labelled

- **Priority:** M1
- **Source:** V2 §1, §2; ADR-016

All external services shall have deterministic simulators with fault injection, labelled Simulated in the UI, with live and simulated credentials, data and paths kept apart.

**Acceptance criteria**

- Given a simulated email, when shown in the activity log, then it is labelled Simulated.

## REQ-OPS-004: Hosted pilot operations

- **Priority:** M5
- **Source:** V2 §11

The hosted pilot shall use one managed web service, a worker and managed PostgreSQL with HTTPS, protected secrets, health checks, redacted logs, metrics, traces, alerts, daily backups, tested restore, rollback and cost limits.

**Acceptance criteria**

- Given a restore drill, when run, then the restored database passes smoke tests and the result is recorded.

## REQ-OPS-005: Status and documentation

- **Priority:** M1
- **Source:** V2 §2, §12; ADR-026

The repository shall maintain README.md, AGENTS.md, CLAUDE.md, docs/STATUS.md, docs/requirements/ and docs/architecture/, proportional to the implemented milestone, distinguishing implemented, simulated, blocked and planned capabilities.

**Acceptance criteria**

- Given a session ends, when STATUS.md is read, then it names the last verified state, test results and the next task.

## REQ-OPS-006: No unauthorized external effects

- **Priority:** All
- **Source:** V2 §11

The team shall never publish, incur costs, contact real people or connect live accounts without the owner's authorization.

**Acceptance criteria**

- Given a live connector, when no authorization is recorded, then it cannot be activated.


## REQ-OPS-007: Hosted review demo

- **Priority:** M1
- **Source:** Project lead, 2026-12-21 ("host the app somewhere I can ask people to review it"); ADR-032

The system shall offer a hosted review demo that anyone with the link can open over HTTPS without installing anything, running the same code as `main` with only fictional data and simulated services, using the non-owner database role, and returning to the original demo state on every restart.

**Acceptance criteria**

- Given the demo image, when it starts with 512 MB of memory, then the health check, the web page and a demo sign-in work.
- Given a reviewer has changed the demo (for example moved the demo clock), when the container restarts, then the original demo state is back.
- Given the demo image, when it is built, then its base images are the same pinned digests as the main image.
