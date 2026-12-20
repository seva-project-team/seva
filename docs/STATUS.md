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

## Test results

Live numbers come from CI on every PR and on `main`, so this file doesn't repeat counts (that made parallel PRs
collide). CI runs ruff, the backend unit, integration and functional suites with a coverage gate, the frontend
unit and integration tests, Kannada coverage, the UI tests in Chromium, the traceability check and the image build.
The traceability matrix and UI screenshots are attached to each CI run as artifacts.

- Live walkthrough (`make demo`) against the running API: all checks pass.
- Docker: `make up` builds one image from digest-pinned bases and brings up db → migrate+seed → api + worker, then
  checks health, the web page and a demo sign-in. CI runs it twice to prove it can be repeated.

## Simulated vs implemented

Implemented for real: data model, row-level security, placement and conflict logic, worker, outbox,
Steward policy engine, AI gateway, settings, UI, i18n, message skills and the hook pipeline (ADR-029), the
append-only outcome store with versioned metrics and statistics (ADR-030).
Simulated (labelled in the UI): AI providers (Lantern, Banyan), mail/calendar/meet/SMS connectors (incl. sign-in codes),
NGO verification, email verification, MCP server. Real vendors are listed as Planned, including OpenRouter, Sarvam AI,
Krutrim and AI4Bharat IndicTrans2 (ADR-027); custom providers are address-checked and saved as Requires setup, never called.

## Known gaps

The gaps between the code and the accepted ADRs are listed in `docs/architecture/arc42.md` §11.2
(Manager suggestions, passport certificates, the self-learning loop, automatic skill suggestions, Kannada review). M1 requirements without a test:
`docs/requirements/untested-m1.txt` (only shrinks; trimmed in cleanup PRs). Full matrix: `make trace` or the CI artifact.

## Next task

Design approved 2026-12-20; closing the §11.2 gaps one PR at a time. Done: phone + one-time code sign-in,
AI provider catalogue (OpenRouter, Indian providers, custom provider), modern UI, conflict-proof generated files,
agent skills and hooks (ADR-029), NGO skill wording and suggested skill changes, the measurement layer for
self-learning (outcome store, metrics, statistics, hard limits, Insights), dead-letter review (REQ-REL-002), shared lane
lifecycle (ADR-009), data export, correction and deletion with the 30-day purge (REQ-PRV-007), repository-rule and
M1 scenario tests, migration round trip and dependency audits in CI, resumable NGO registration (REQ-NGO-001),
scheduling lane with calendar holds (REQ-AGT-011), connector accounts and routing (REQ-CON-002), goal composer
(REQ-UIX-005), installable PWA with offline check-in (REQ-UIX-001), activity and impact charts (REQ-INS-001/002),
verified invitation links (REQ-IDN-003), admin two-step sign-in (REQ-IDN-004), named tests for every
REQ-QA-001 failure case and scenario D (REQ-QA-003). **M1: all 65 requirements have tests.** Next, M2: Manager suggestions (ADR-021),
passport certificates and share links (REQ-PAS-001), skill suggestions from observed reply rates.

## Blockers

- Branch protection on `main` needs GitHub Pro for a private repo, so CI is advisory until then.
