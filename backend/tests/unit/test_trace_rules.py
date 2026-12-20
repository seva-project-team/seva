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
    real = (ROOT / "docs/requirements/untested-m1.txt").read_text().splitlines(keepends=True)
    gaps = [ln for ln in real if ln.startswith("REQ-")]
    assert gaps, "the baseline lists at least one known gap"
    # dropping a requirement that still has no test must fail; feature PRs cover gaps over time, so try each
    results = [_run(monkeypatch, tmp_path, "".join(ln for ln in real if ln != g)) for g in gaps]
    assert 1 in results
