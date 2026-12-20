"""Unit: the repository keeps its one-command start, its living documentation and its traceability rules
(REQ-OPS-001, REQ-OPS-005, REQ-QA-005)."""

import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# Covers: REQ-OPS-001
def test_one_documented_start_command_with_migrations_seed_and_example_env():
    readme, compose, make = read("README.md"), read("docker-compose.yml"), read("Makefile")
    assert "docker compose up --build" in readme and "http://localhost:8000" in readme
    assert '"8000:8000"' in compose and "alembic upgrade head" in compose + read("Dockerfile")
    assert re.search(r"^reset:.*reseed", make, re.M) and "app.seed" in make
    env = read(".env.example")
    assert "SEVA_DATABASE_URL" in env and "SEVA_SECRET_KEY" in env


# Covers: REQ-OPS-005
def test_living_docs_exist_and_status_names_verified_state_results_and_next_task():
    docs = ("README.md", "AGENTS.md", "CLAUDE.md", "docs/STATUS.md", "docs/requirements", "docs/architecture/arc42.md")
    for rel in docs:
        assert (ROOT / rel).exists(), rel
    status = read("docs/STATUS.md")
    for heading in ("## Test results", "## Simulated vs implemented", "## Known gaps", "## Next task", "## Blockers"):
        assert heading in status, heading
    assert "AGENTS.md" in read("CLAUDE.md")


def _trace():
    spec = importlib.util.spec_from_file_location("trace_script", ROOT / "scripts" / "trace.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Covers: REQ-QA-005
def test_every_test_file_names_requirements_and_the_matrix_marks_untested(monkeypatch, tmp_path):
    files = [*(ROOT / "backend" / "tests").rglob("test_*.py"), *(ROOT / "frontend" / "src").rglob("*.test.ts*"),
             *(ROOT / "frontend" / "e2e").rglob("*.spec.ts")]
    assert files and [f.name for f in files if "REQ-" not in f.read_text(encoding="utf-8")] == []
    trace = _trace()
    reqs, refs = trace.requirements(), trace.references()
    untested = sorted(set(reqs) - set(refs))
    out = tmp_path / "matrix.md"
    monkeypatch.setattr(sys, "argv", ["trace.py", "--markdown", str(out)])
    trace.main()
    matrix = out.read_text()
    assert all(r in matrix for r in reqs)
    if untested:  # a requirement with no test is marked untested in the published matrix
        line = next(ln for ln in matrix.splitlines() if untested[0] in ln)
        assert "**untested**" in line
