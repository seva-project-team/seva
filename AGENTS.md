# AGENTS.md: how to build Seva

This is the single source of rules for anyone (human or AI agent) changing this repository.
`CLAUDE.md` only points here. Design decisions live in `docs/architecture/`: the arc42 design document with C4 diagrams and the ADRs
(shared draft: https://claude.ai/artifact/NVkKcAXB1yppjasxhVfNmV). Requirements: `docs/SEVA_MASTER_PROMPT_V2.md`.
**No implementation starts until the ADRs it depends on are accepted there.**

## 1. Golden rule: deterministic first

Prefer a tool that gives the same answer every time over a model that might not.

| Need | Use | Not |
|---|---|---|
| Formatting, imports, lint | `ruff` (backend), `tsc` (frontend) | hand formatting, asking a model |
| Dependency versions | `uv.lock`, `package-lock.json`, exact pins | `latest`, ranges, unpinned images |
| Database shape | Alembic migrations | editing tables by hand |
| Test data | `python -m app.seed --reset` (fictional, repeatable) | ad-hoc rows, real people |
| Time in tests | the simulated clock (`app/clock.py`) | `datetime.now()` in domain code |
| AI in tests and CI | simulated providers (`sim-lantern`, `sim-banyan`) | any real model call |
| Integrations | simulated connectors behind the same interface | real accounts, real messages |
| Agent orchestration | deterministic Manager plan + Steward policy | letting a model decide permissions |

A model may draft text (an invitation, a summary). It may never decide who is allowed to do what,
change a permission, or skip a Steward check.

## 2. Commands (always use these)

```bash
make setup    # install exact locked dependencies
make reset    # migrate + wipe + reseed the demo database
make test     # backend tests, frontend typecheck, Kannada coverage
make lint     # ruff
make api / make worker / make web
make demo     # live end-to-end M1 walkthrough (API running, worker stopped)
docker compose up --build   # the whole stack, reproducibly
```

Before you say a change is done: `make lint && make test` pass, and the frontend builds (`npm run build`).
If a test fails, explain why; never skip, delete or weaken a test to get green.

## 3. Architecture rules you must not break

1. **One volunteer identity, isolated NGOs.** NGO data is reached only in that NGO's scope. The API and
   worker connect as `seva_app` (not the table owner), so PostgreSQL row-level security always applies.
   New tables must be added to a table group in `app/models.py` and get a policy in `migrations/security.py`.
2. **Private schedules.** No NGO may read another NGO's commitments or learn why someone declined.
   Overlap checks go through the `sched_*` SQL functions only.
3. **Every state change is persisted** with a transition record (applications, offers, commitments, agencies).
4. **Side effects go through the outbox** with an idempotency key. Never call a connector directly from a lane.
5. **Steward checks every agent action** against the NGO's versioned policy. Hard rules (no payments in the
   pilot, no contact without consent) cannot be turned off.
6. **AI settings are versioned**; a run keeps the settings version it started with. Unsupported effort values
   are rejected at save time, never silently sent.
7. **Demo features exist only outside production** (`SEVA_ENV`). Demo identities and simulation controls must
   never be reachable when `SEVA_ENV=production`.
8. **Secrets** are encrypted at rest, write-only in the API, and never logged, put in prompts or stored in the
   browser.

## 4. Coding standards

- Python 3.13, FastAPI, SQLAlchemy 2, line length 120. Type hints on public functions.
- React 19 + TypeScript, plain CSS. Every user-visible string goes through `t()`; add the Kannada text to
  `frontend/src/locales/kn.json` (`npm run i18n:check` must pass). Kannada is machine-drafted until a native
  speaker reviews it.
- Status is never shown by colour alone (badge = icon + text). Phone-first layouts.
- Times are stored in UTC and shown in India time (IST).
- Explain non-obvious decisions in a short comment a second-year engineering student can follow.

## 5. Data and safety

- Fictional data only. Never add real names, phone numbers, emails or NGO registry numbers to seed, tests or docs.
- No real outreach, publishing, payments or live account connections without the project owner's written go-ahead.
- Volunteers must be 18+ until the guardian flow exists.

## 6. Pipeline (CI)

`.github/workflows/ci.yml` runs on every push and pull request, offline from any AI provider:
locked install → ruff → migrations on a fresh PostgreSQL → pytest → frontend typecheck → Kannada coverage →
production build → Docker image build. A red pipeline blocks merging.

## 7. Keeping context

- Update `docs/STATUS.md` (what works, tests, next task, blockers) at the end of each working session.
- Record a new architectural decision as an ADR in `docs/architecture/` before building it.
- Commit messages: imperative summary line, then what and why.
