"""Unit: build and deploy use pinned inputs and one repeatable command (REQ-OPS-001, REQ-OPS-002)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIGEST = re.compile(r"^[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}$")


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def recipe(target: str) -> str:
    """The target line and the commands under it."""
    m = re.search(rf"^{re.escape(target)}:.*\n(?:\t.*\n)*", read("Makefile"), re.M)
    assert m, f"Makefile has no target {target}"
    return m.group(0)


# Covers: REQ-OPS-001
def test_every_external_image_is_pinned_by_version_and_digest():
    images = re.findall(r"^FROM (\S+)", read("Dockerfile"), re.M)
    for rel in ("docker-compose.yml", ".github/workflows/ci.yml"):
        images += re.findall(r"^\s+image: (\S+)", read(rel), re.M)
    external = [i for i in images if i != "seva:local"]
    assert len(external) >= 5 and [i for i in external if not DIGEST.match(i)] == []
    # CI tests on the same PostgreSQL that the app runs on
    assert len({i for i in external if i.startswith("postgres:")}) == 1


# Covers: REQ-OPS-001
def test_dependencies_install_only_from_lock_files():
    dockerfile = read("Dockerfile")
    assert "npm ci" in dockerfile and "uv sync --frozen" in dockerfile
    assert re.search(r"uv==\d+\.\d+\.\d+", dockerfile)
    assert "uv sync --frozen" in recipe("setup") and "npm ci" in recipe("setup")
    assert re.search(r"^export UV_FROZEN := 1$", read("Makefile"), re.M)


# Covers: REQ-OPS-001
def test_api_and_worker_run_the_one_image_that_was_built():
    compose = read("docker-compose.yml")
    assert len(re.findall(r"^\s+build:", compose, re.M)) == 1
    assert compose.count("image: seva:local") == 3 and compose.count("pull_policy: never") == 2
    assert "export BUILDX_NO_DEFAULT_ATTESTATIONS := 1" in read("Makefile")  # else every rebuild looks new


# Covers: REQ-OPS-001
def test_make_up_builds_deploys_waits_and_checks_without_touching_data():
    assert re.match(r"up: build\b", recipe("up")) and " deploy" in recipe("up")
    deploy = recipe("deploy")
    assert "--no-build" in deploy and "--wait" in deploy and " smoke" in deploy
    for target in ("build", "deploy", "up", "down"):
        assert "--volumes" not in recipe(target) and "--reset" not in recipe(target), target
    assert "--volumes" in recipe("fresh") and "DELETE" in recipe("fresh")  # the only target that wipes data


# Covers: REQ-OPS-002
def test_ci_runs_make_up_twice():
    ci = read(".github/workflows/ci.yml")
    assert len(re.findall(r"^\s+(?:run: )?make up$", ci, re.M)) == 2
    assert 'test "$before" = ' in ci  # the second run must not replace a single container
