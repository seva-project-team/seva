---
name: open-pr
description: Prepare and open a Seva pull request that meets AGENTS.md §5. Use whenever a change is ready to go to main.
---
# Open a PR

1. Branch from up-to-date `main`. Never push to `main` directly.
2. Run the gates:
   - `make lint && make test`
   - for UI changes, `make e2e` (needs `make reset`, `npm run build` and `make api`)
3. Ratchet:
   - If coverage rose, raise `fail_under` in `backend/pyproject.toml`. Never lower it.
   - Regenerate the traceability baseline and matrix (see the add-requirement skill).
4. Update `docs/STATUS.md` (test counts, gaps, next task). Update README.md if anything user-facing changed. Update arc42 §11.2 if a gap closed.
5. Commit messages end with the attribution lines from the session instructions.
6. PR body follows `.github/pull_request_template.md`: Summary, Why, Changes, Requirements, Tests (unit, integration, functional), Verification checklist, Risks.
7. Push with `git -c push.negotiate=true push -u origin <branch>`, open the PR with `gh api repos/vivekbasappa/seva/pulls`, then watch CI.
