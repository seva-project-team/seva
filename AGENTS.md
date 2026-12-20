# AGENTS.md: how to build Seva

This is the single source of rules for anyone (human or AI agent) changing this repository.
`CLAUDE.md` only points here. Design decisions live in `docs/architecture/`: the arc42 design document with C4 diagrams and the ADRs
(shared draft: https://claude.ai/artifact/NVkKcAXB1yppjasxhVfNmV). Requirements: `docs/requirements/`.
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
make up       # the whole stack in Docker: build, migrate, seed, serve, check (safe to repeat)
```

Before you say a change is done: `make lint && make test` pass (all three suites, coverage gate, traceability), and the
frontend builds (`npm run build`).
If a test fails, explain why; never skip, delete or weaken a test to get green.

## 3. Architecture rules you must not break

1. **One volunteer identity, isolated NGOs.** NGO data is reached only in that NGO's scope. The API and
   worker connect as `seva_app` (not the table owner), so PostgreSQL row-level security always applies.
   New tables must be added to a table group in `app/models.py` and get a policy in `migrations/security.py`.
   Session dependencies are always declared `Depends(staff_db, scope="function")` (likewise `personal_db` and
   `admin_db`) so the write commits before the response is sent; `tests/unit/test_commit_before_response.py` checks it.
2. **Private schedules.** No NGO may read another NGO's commitments or learn why someone declined.
   Overlap checks go through the `sched_*` SQL functions only.
3. **Every state change is persisted** with a transition record (applications, offers, commitments, agencies).
4. **Side effects go through the outbox** with an idempotency key, via `actions.propose`, which runs the fixed
   hook pipeline around it (ADR-029: before-hooks with the Steward first, after-hooks that check the output).
   Never call a connector directly from a lane, and never add, skip or reorder hooks without an ADR.
   Agent messages come from a versioned skill (`skills.draft`), never a prompt written inside a lane.
5. **Steward checks every agent action** against the NGO's versioned policy. Hard rules (no payments in the
   pilot, no contact without consent) cannot be turned off.
6. **AI settings are versioned**; a run keeps the settings version it started with. Unsupported effort values
   are rejected at save time, never silently sent.
7. **Demo features exist only outside production** (`SEVA_ENV`). Demo identities and simulation controls must
   never be reachable when `SEVA_ENV=production`.
8. **Secrets** are encrypted at rest, write-only in the API, and never logged, put in prompts or stored in the
   browser.
9. **Evidence, not guesses.** Outcomes go to the append-only `outcome_signals` store (`engine/outcomes.py`,
   opaque subjects and numbers only). Metrics are defined in `engine/metrics.py`: change a definition, bump its
   version. Decisions from data use `engine/stats.py` (intervals, tests, minimum samples, guards), and anything
   the learning loop may change must pass `engine/learning_limits.py`. Never loosen those limits in the same PR
   as a learning feature.

## 4. Tests: every change ships with them

No feature, fix or behaviour change is merged without tests in the same PR. Each feature needs all three kinds:

| Suite | Folder | What it proves | Rules |
|---|---|---|---|
| Unit | `backend/tests/unit`, `frontend/src/__tests__` (components in jsdom) | one function or class behaves correctly | no database, no network, milliseconds |
| Integration | `backend/tests/integration`, `frontend/src/__tests__/shell.test.tsx` | services work together on real PostgreSQL (row-level security, locks, worker, outbox) | seeded DB via `fresh_db`; simulated providers only |
| Functional | `backend/tests/functional`, `frontend/e2e` (Playwright) | a user-visible feature works end to end over HTTP or in the browser | drive the API like the UI does; check privacy from every role's side; UI at 360 and 1440 px, English and Kannada |

- Every test names the requirement IDs it covers in its docstring, e.g. `"""REQ-SCHED-003: overlap refused privately."""`.
  `scripts/trace.py` fails CI if an M1 requirement has no test or a test names an unknown ID.
- A bug fix starts with a failing test that reproduces the bug.
- Coverage may only go up. The gate is `fail_under` in `backend/pyproject.toml`; raise it in a cleanup PR when coverage rises,
  never lower it to make a PR pass. Never skip, delete or weaken a test to get green.
- Tests are deterministic: fixed seed data, the simulated clock, simulated providers, no sleeps waiting for luck.
- Run `make test` before opening a PR; use `make test-unit` while iterating.

## 5. Pull requests

Every change to `main` goes through a PR (no direct pushes). Fill in `.github/pull_request_template.md`: summary,
why, requirement IDs, the tests added in each suite, and how you verified it. CI must be green before merging.

Keep `README.md` current in the same PR: if a change affects how to run, try, test or find something
described there, update it. The README stays short and only says what a newcomer needs (what Seva is, quick
start, demo people, how to develop and test, layout, where the docs are); details belong in `docs/`.

## 6. Coding standards

- Python 3.13, FastAPI, SQLAlchemy 2, line length 120. Type hints on public functions.
- React 19 + TypeScript, plain CSS built from `frontend/src/styles/tokens.css` (spec: `docs/design-system.md`,
  ADR-028). Use tokens only, never raw colours (a test fails on hex values). Build screens from the shared
  components in `components/ui.tsx`; use Radix primitives for menus, tabs, dialogs and toasts, and Lucide icons.
- Every user-visible string goes through `t()`; add its Kannada text to the feature's own file,
  `frontend/src/locales/kn/<feature>.json` (and `en/<feature>.json` for dotted or dynamic keys), never to the
  base `kn.json`/`en.json`, so parallel PRs add files instead of conflicting on one. `npm run i18n:check` must pass;
  it also refuses a key defined in two files. Kannada is machine-drafted until a native speaker reviews it.
- Status is never shown by colour alone (badge = icon + text). Phone-first layouts.
- Times are stored in UTC and shown in India time (IST).
- Explain non-obvious decisions in a short comment a second-year engineering student can follow.

## 7. Data and safety

- Fictional data only. Never add real names, phone numbers, emails or NGO registry numbers to seed, tests or docs.
- No real outreach, publishing, payments or live account connections without the project owner's written go-ahead.
- Volunteers must be 18+ until the guardian flow exists.

## 8. Pipeline (CI)

`.github/workflows/ci.yml` runs on every push and pull request, offline from any AI provider:
locked install → ruff → migrations on a fresh PostgreSQL → unit → integration → functional tests → coverage
gate → requirements traceability → frontend typecheck, unit tests, Kannada coverage, production build →
UI tests in Chromium (layout, touch targets, axe accessibility; screenshots kept as an artifact) →
Docker image build and `make up` twice. A red pipeline blocks merging.

## 9. Keeping context

- Update `docs/STATUS.md` (what works, tests, next task, blockers) at the end of each working session.
- Record a new architectural decision as an ADR in `docs/architecture/` before building it.
- Commit messages: imperative summary line, then what and why.

## 10. Hooks and skills for AI coding agents

`.claude/settings.json` wires deterministic hooks from `scripts/claude_hooks.py`:

- **after every edit:** ruff (with safe fixes) on the edited Python file; a Kannada-coverage reminder after UI or locale edits.
- **before `git commit`:** ruff, `scripts/trace.py` and the i18n check. The commit is blocked if any fails, or if app code changed with no test changed. There is also a README reminder when user-facing parts change.

`.claude/skills/` holds repeatable playbooks: `add-requirement`, `add-adr`, `add-lane-or-skill`, `add-ai-provider`, `add-connector`, `open-pr` and `resolve-generated-conflicts`. Follow the matching skill instead of improvising. The hooks back up these rules; they don't replace `make lint && make test`.

## 11. Generated and shared files (avoid merge conflicts)

Several PRs are usually open at once, so feature PRs never commit generated numbers:

- The traceability matrix is not in git. `make trace` writes a local copy, and CI uploads it as an artifact.
- `docs/requirements/untested-m1.txt` only shrinks, and only in cleanup PRs (`python3 scripts/trace.py --write-baseline`, or check with `--strict`). Feature PRs just add tests: CI reports covered baseline entries without failing.
- `docs/STATUS.md` holds no test counts. Update its narrative (what works, gaps, next).
- The coverage gate (`fail_under`) is raised in cleanup PRs, not in every feature PR.
- Locale files are kept sorted by key (`npm run i18n:sort`; `i18n:check` fails if they aren't), so new strings from different PRs land in different places.
- To resolve a conflict anyway, merge `main` into the branch (never rebase) and follow `.claude/skills/resolve-generated-conflicts`.
