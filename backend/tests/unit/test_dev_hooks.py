"""Claude Code development hooks (scripts/claude_hooks.py): pure decision rules.

These enforce AGENTS.md §4-5 during AI-assisted development; the agent-side skills and hooks get their own
requirements with ADR-029.
"""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("claude_hooks", ROOT / "scripts" / "claude_hooks.py")
hooks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hooks)


def test_detects_git_commit_in_chains_and_with_options():
    assert hooks.is_git_commit("git commit -m 'x'")
    assert hooks.is_git_commit("git add -A && git -c user.name=Claude -c user.email=a@b commit -q -F -")
    assert hooks.is_git_commit("cd repo; git --no-pager commit")
    assert not hooks.is_git_commit("git commit-tree abc")
    assert not hooks.is_git_commit("git status && git log")
    assert not hooks.is_git_commit("echo 'git commit'")
    assert not hooks.is_git_commit("")


def test_app_change_without_tests_is_blocked():
    assert hooks.commit_problems(["backend/app/api/auth.py"])
    assert hooks.commit_problems(["frontend/src/pages/Auth.tsx", "README.md"])
    assert not hooks.commit_problems(["backend/app/api/auth.py", "backend/tests/unit/test_otp_rules.py"])
    assert not hooks.commit_problems(["frontend/src/App.tsx", "frontend/e2e/ui.spec.ts"])
    # docs, locales and tooling don't need tests
    assert not hooks.commit_problems(["docs/STATUS.md", "frontend/src/locales/kn.json", ".claude/settings.json"])


def test_readme_reminder_for_user_facing_changes():
    assert hooks.commit_reminders(["frontend/src/pages/Org.tsx"])
    assert not hooks.commit_reminders(["frontend/src/pages/Org.tsx", "README.md"])
    assert not hooks.commit_reminders(["backend/app/domain/otp.py"])


# Covers: REQ-SKL-010
def test_settings_wire_the_hooks():
    s = json.loads((ROOT / ".claude" / "settings.json").read_text())
    assert "pre-commit" in s["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    gates = (ROOT / "scripts" / "claude_hooks.py").read_text()
    assert '"ruff", "check"' in gates and "scripts/trace.py" in gates  # lint and traceability before a commit
    assert "after-edit" in s["hooks"]["PostToolUse"][0]["hooks"][0]["command"]
    for skill in ROOT.glob(".claude/skills/*/SKILL.md"):
        head = skill.read_text().split("---")[1]
        assert "name:" in head and "description:" in head, skill


def test_non_commit_commands_pass_without_running_gates(monkeypatch):
    called = []
    monkeypatch.setattr(hooks, "_run", lambda *a, **k: called.append(a) or (True, ""))
    assert hooks.pre_commit({"tool_input": {"command": "ls -la"}}) == 0
    assert called == []
