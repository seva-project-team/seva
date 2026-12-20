# Status

_Last updated 2026-12-20. Governing spec: `docs/SEVA_MASTER_PROMPT_V2.md`. Design frozen; priorities in `BACKLOG.md`._

## Milestone 1: done (all six V2 acceptance areas pass)

| V2 M1 requirement | Where | Proof |
|---|---|---|
| 1. One start command, migrations, repeatable seed, env example, local-only role switcher; two fictional NGOs, dual-role person, person with no NGO | `docker-compose.yml`, `app/seed.py`, `/api/demo/*` | `docker compose up --build` verified; seed run twice; demo routes 404 in production |
| 2. Signup, agency registration (simulated verification), publish, search, membership, apply, offer, accept, cancel, combined calendar; every transition persisted | `app/domain/placement.py`, `api/personal.py`, `api/platform.py` | `test_placement.py`, `test_api.py` |
| 3. Overlap at A and B: B can't confirm, see A, or learn why; later slot confirmed; simultaneous accept race | `sched_*` SQL functions, advisory locks | `test_simultaneous_overlapping_accepts`, `test_full_http_path_conflict_then_later_slot`, `scripts/walkthrough.py` |
| 4. Durable workflow: Manager, Steward, recruitment and personal-assistant lanes; auto matching, opt-in invites, one out-of-scope decision, resumption; worker restart with no duplicate | `app/engine/*`, `app/worker.py` | `test_workflow.py`; walkthrough kills the worker (SIGKILL) while an invitation is queued: exactly one email |
| 5. Two model profiles with different effort, simulated mail/calendar/meet, settings reach the worker; activity log, attendance, cross-NGO verified hours (volunteer only) | `engine/ai_config.py`, `providers/sim.py`, `connectors/` | AI call records show `budget_tokens 4096` (A) and `effort medium` (B); Asha's passport 240 min = 120 A + 120 B |
| 6. Tests, explanation, demo commands | `make test`, `make demo`, README | see below |

## Test results (latest run)

- Backend: **37 passed**: 20 unit, 10 integration, 7 functional. Coverage 74% (gate 74%, only moves up). Ruff clean.
- Frontend: 6 unit tests (vitest), typecheck clean, production build OK, Kannada coverage 265/265 strings.
- Live walkthrough (`make demo`) against the running API: all checks pass.
- Docker: image builds; compose brings up db → migrate+seed → api + worker; `/api/health` OK.

## Simulated vs implemented

Implemented for real: data model, row-level security, placement and conflict logic, worker, outbox,
Steward policy engine, AI gateway, settings, UI, i18n.
Simulated (labelled in the UI): AI providers (Lantern, Banyan), mail/calendar/meet/SMS connectors,
NGO verification, email verification, MCP server. Real vendors are listed as Planned.

## Known gaps

- Kannada text is machine-drafted; needs native-speaker review.
- Phone layout works (single column) but bottom navigation is not built yet.
- Personal assistant settings screen saves mode only; per-person model choice is basic.
- Starlette prints a deprecation warning about the test client's httpx; harmless.

## Next task

Phone polish (bottom nav), then passport certificates and simple Insights charts (see BACKLOG.md).

## Blockers

- GitHub: this environment can't create repositories. Waiting for Vivek to create an empty private
  `vivekbasappa/seva`; then push the local `main` branch.
