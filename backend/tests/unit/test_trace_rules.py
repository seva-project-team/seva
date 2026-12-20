"""scripts/trace.py: the known-gaps baseline only fails the build in --strict mode when it is stale,
so parallel feature PRs don't have to edit (and collide on) the generated files."""

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("trace_script", ROOT / "scripts" / "trace.py")
trace = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(trace)


def _run(monkeypatch, tmp_path, baseline: str, *flags: str) -> int:
    f = tmp_path / "untested.txt"
    f.write_text(baseline)
    monkeypatch.setattr(trace, "BASELINE", f)
    monkeypatch.setattr(sys, "argv", ["trace.py", *flags])
    return trace.main()


def test_stale_baseline_entry_warns_by_default_and_fails_when_strict(monkeypatch, tmp_path, capsys):
    real = (ROOT / "docs/requirements/untested-m1.txt").read_text()
    covered = "REQ-IDN-004 Phone sign-in and secure sessions\n"  # has tests
    assert _run(monkeypatch, tmp_path, real + covered) == 0
    assert "cleanup PR can drop it" in capsys.readouterr().out
    assert _run(monkeypatch, tmp_path, real + covered, "--strict") == 1


def test_new_untested_m1_requirement_always_fails(monkeypatch, tmp_path):
    """An M1 requirement that has no test and is not in the baseline fails the build, strict or not.
    Simulated by hiding the tests of one M1 requirement, so this keeps working once every M1 item is covered."""
    reqs = trace.requirements()
    victim = next(rid for rid, r in reqs.items() if r["priority"].startswith("M1"))
    real_refs = trace.references
    monkeypatch.setattr(trace, "references", lambda: {k: v for k, v in real_refs().items() if k != victim})
    header = "# M1 requirements without a test yet.\n"
    assert _run(monkeypatch, tmp_path, header) == 1
    assert _run(monkeypatch, tmp_path, header + f"{victim} {reqs[victim]['title']}\n") == 0  # a known gap passes
