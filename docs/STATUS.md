# Status

_Last updated 2026-12-21. Governing spec: `docs/requirements/` and `docs/architecture/`. Design frozen; priorities in `BACKLOG.md`._

The Passport browser test now waits for the selected link’s revoked status before reloading the signed-out view. CI checks this flow in English and Kannada.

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

The gaps between the code and the accepted ADRs are listed in `docs/architecture/arc42.md` §11.2 (checked
2026-12-21 through PR 49): agents reading the learned settings, learning from real outcomes, demo scenarios A–C,
Kannada review. M1 requirements without a test: `docs/requirements/untested-m1.txt` (empty). Full matrix:
`make trace` or the CI artifact.

## Next task

M1 is done and the M2 work through PR 49 is merged: Manager suggestions, passport history, certificates and share
links, QR check-in, staffing board, smart matching, readable privacy preview, per-feature locale files and the
self-learning loop. Next: make lanes and matching read `learning.active_config()`, then the growth features in
ADR-031 order (social sharing, NGO discovery agent, NGO network, marketplace map), one PR each.

## Blockers

- Branch protection on `main` needs GitHub Pro for a private repo, so CI is advisory until then.
