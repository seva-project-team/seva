---
name: resolve-generated-conflicts
description: Resolve merge conflicts between parallel Seva PRs in generated or shared files (traceability, STATUS, coverage gate, kn.json, ADR index). Use when GitHub reports a PR as conflicting.
---
# Resolve conflicts in shared files

Merge, never rebase or force-push: `git fetch origin && git merge origin/main`.

| File | Resolution |
|---|---|
| `docs/requirements/untested-m1.txt` | Take either side, then `python3 scripts/trace.py --write-baseline` |
| `docs/requirements/TRACEABILITY.md` | `python3 scripts/trace.py --markdown docs/requirements/TRACEABILITY.md` |
| `backend/pyproject.toml` `fail_under` | Take the higher value. After tests, raise it to the new floor if coverage rose |
| `frontend/src/locales/*.json` | Keep both sides' keys, then check the JSON still parses and run `npm run i18n:check` |
| `docs/STATUS.md` | Re-run the suites and write the real counts |
| ADR index / arc42 ADR table | Keep both rows, in number order |

Then run the full gates (`make lint && make test`, plus `make e2e` for UI changes), commit "Merge main into <branch>", and push.
