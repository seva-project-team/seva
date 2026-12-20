# Status

_Last updated 2026-12-20. Governing spec: `docs/requirements/` and `docs/architecture/`. Design frozen; priorities in `BACKLOG.md`._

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

- Backend: **81 passed** (unit, integration, functional). Coverage 78.5% (gate 78%, only moves up). Ruff clean.
- Frontend: 6 unit tests (vitest), typecheck clean, production build OK, Kannada coverage 278/278 strings.
- Live walkthrough (`make demo`) against the running API: all checks pass.
- Docker: image builds; compose brings up db → migrate+seed → api + worker; `/api/health` OK.

## Simulated vs implemented

Implemented for real: data model, row-level security, placement and conflict logic, worker, outbox,
Steward policy engine, AI gateway, settings, UI, i18n.
Simulated (labelled in the UI): AI providers (Lantern, Banyan), mail/calendar/meet/SMS connectors,
NGO verification, email verification, MCP server. Real vendors are listed as Planned, including OpenRouter, Sarvam AI, Krutrim and AI4Bharat
IndicTrans2 (ADR-027); custom providers are address-checked and saved as Requires setup, never called.

## Known gaps

The gaps between the code and the accepted ADRs are listed in `docs/architecture/arc42.md` §11.2 (sign-in by phone
OTP, PWA and offline check-in, shared lane lifecycle, dead-letter review, Manager suggestions, data export and
deletion, invitation linking, waitlist promotion, browser tests, Kannada review). M1 requirements without a test:
`docs/requirements/untested-m1.txt` (20 of 65 today); `docs/requirements/TRACEABILITY.md` is the full matrix.

## Next task

Feature coding is paused until Vivek reviews the design set. After that: close the §11.2 gaps that block M1
(phone OTP, PWA shell, lane lifecycle, dead-letter review, data workflows) with tests for each untested M1
requirement, then passport certificates and simple Insights charts.

## Blockers

- Branch protection on `main` needs GitHub Pro for a private repo, so CI is advisory until then.
