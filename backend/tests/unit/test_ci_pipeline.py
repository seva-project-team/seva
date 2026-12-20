"""Unit: the CI pipeline runs every check the requirements list (REQ-OPS-002)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


# Covers: REQ-OPS-002
def test_ci_runs_lint_types_migrations_tests_browser_dependencies_and_image():
    checks = {
        "lint": "ruff check",
        "type checks": "npm run typecheck",
        "migrations apply": "alembic upgrade head",
        "migrations round-trip": "alembic downgrade base",
        "models match migrations": "alembic check",
        "unit tests": "tests/unit",
        "integration tests": "tests/integration",
        "functional tests": "tests/functional",
        "coverage gate": "coverage report",
        "frontend tests": "npm test",
        "translations": "npm run i18n:check",
        "browser tests": "npm run e2e",
        "python dependency audit": "pip-audit",
        "npm dependency audit": "npm audit",
        "image build": "docker build",
        "traceability": "scripts/trace.py",
    }
    missing = [name for name, cmd in checks.items() if cmd not in CI]
    assert missing == []


def test_ci_never_calls_real_providers():
    assert "OPENAI" not in CI.upper() and "ANTHROPIC_API_KEY" not in CI
