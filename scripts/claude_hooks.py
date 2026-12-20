#!/usr/bin/env python3
"""Claude Code hooks for building Seva (wired up in .claude/settings.json).

Plain, deterministic checks that run around an AI coding session, so the build rules in AGENTS.md
are enforced by code instead of being remembered:

- after-edit:  lint the Python file that was just edited (ruff --fix), and re-check Kannada coverage
               after a locale file changes.
- pre-commit:  before `git commit`, run the fast gates (ruff, requirements traceability, i18n check)
               and block the commit if one fails. It also blocks a commit that changes app code without
               touching any test, and reminds about README.md when user-facing parts change.

Claude Code sends the tool call as JSON on stdin. Exit code 2 blocks the action and shows stderr to
the agent; exit 0 lets it continue. Usage: claude_hooks.py after-edit | pre-commit
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APP_CODE = re.compile(r"^(backend/app/|frontend/src/(?!__tests__/|locales/))")
TEST_CODE = re.compile(r"^(backend/tests/|frontend/src/__tests__/|frontend/e2e/)")
USER_FACING = re.compile(r"^(backend/app/api/|frontend/src/pages/|Makefile$|docker-compose\.yml$|\.github/workflows/)")


def is_git_commit(command: str) -> bool:
    """True for `git commit ...`, also inside `a && git commit` chains; false for `git commit-tree` etc."""
    for part in re.split(r"&&|\|\||;", command or ""):
        try:
            words = shlex.split(part)
        except ValueError:
            words = part.split()
        # skip `git -c key=value` style options before the subcommand
        if words[:1] == ["git"]:
            rest = words[1:]
            while rest and rest[0].startswith("-"):
                rest = rest[2:] if rest[0] in ("-c", "-C") else rest[1:]
            if rest[:1] == ["commit"]:
                return True
    return False


def commit_problems(staged: list[str]) -> list[str]:
    """Rules that can be decided from the list of staged files alone."""
    problems = []
    app = [f for f in staged if APP_CODE.match(f)]
    tests = [f for f in staged if TEST_CODE.match(f)]
    if app and not tests:
        problems.append("App code changed but no test changed. AGENTS.md §4: every change ships with tests "
                        f"(changed: {', '.join(app[:5])}).")
    return problems


def commit_reminders(staged: list[str]) -> list[str]:
    if any(USER_FACING.match(f) for f in staged) and "README.md" not in staged:
        return ["User-facing parts changed: check README.md is still accurate (AGENTS.md §5)."]
    return []


def _run(cmd: list[str], cwd: Path) -> tuple[bool, str]:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    return p.returncode == 0, (p.stdout + p.stderr).strip()[-1500:]


def _staged() -> list[str]:
    ok, out = _run(["git", "diff", "--cached", "--name-only"], ROOT)
    return [line for line in out.splitlines() if line] if ok else []


def pre_commit(event: dict) -> int:
    if not is_git_commit(event.get("tool_input", {}).get("command", "")):
        return 0
    staged = _staged()
    failures = commit_problems(staged)
    gates = [(["uv", "run", "ruff", "check", "."], ROOT / "backend"),
             (["python3", "scripts/trace.py"], ROOT)]
    if any(f.startswith("frontend/") for f in staged):
        gates.append((["npm", "run", "-s", "i18n:check"], ROOT / "frontend"))
    for cmd, cwd in gates:
        ok, out = _run(cmd, cwd)
        if not ok:
            failures.append(f"`{' '.join(cmd)}` failed:\n{out}")
    for note in commit_reminders(staged):
        print(note, file=sys.stderr)
    if failures:
        print("Commit blocked by the Seva pre-commit hook:\n- " + "\n- ".join(failures), file=sys.stderr)
        return 2
    return 0


def after_edit(event: dict) -> int:
    path = event.get("tool_input", {}).get("file_path", "")
    if not path:
        return 0
    p = Path(path)
    try:
        rel = p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return 0  # not in this repository
    if rel.startswith("backend/") and rel.endswith(".py"):
        target = rel.removeprefix("backend/")
        ok, out = _run(["uv", "run", "ruff", "check", "--fix", "--quiet", target], ROOT / "backend")
        if not ok:
            print(f"ruff found problems in {rel}:\n{out}", file=sys.stderr)
            return 2
    if rel.startswith("frontend/src/locales/") or (rel.startswith("frontend/src/") and rel.endswith(".tsx")):
        ok, out = _run(["npm", "run", "-s", "i18n:check"], ROOT / "frontend")
        if not ok:
            print(f"Kannada coverage: {out}", file=sys.stderr)  # a reminder; doesn't block mid-edit
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("after-edit", "pre-commit"):
        print(__doc__, file=sys.stderr)
        return 1
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    return after_edit(event) if argv[1] == "after-edit" else pre_commit(event)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
