"""Unit: the Claude Code project skills that guide repeatable work (ADR-029, REQ-SKL-011)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SKILLS = ROOT / ".claude" / "skills"


def frontmatter(path: Path) -> dict:
    text = path.read_text()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert m, f"{path} has no frontmatter"
    return dict(line.split(": ", 1) for line in m.group(1).splitlines() if ": " in line)


# Covers: REQ-SKL-011
def test_required_dev_skills_exist_with_name_and_description():
    for name in ("add-connector", "add-requirement", "add-adr", "add-lane-or-skill"):
        fm = frontmatter(SKILLS / name / "SKILL.md")
        assert fm["name"] == name and len(fm["description"]) > 30


# Covers: REQ-SKL-011
def test_add_requirement_skill_covers_next_id_criteria_and_traceability():
    text = (SKILLS / "add-requirement" / "SKILL.md").read_text()
    assert "next free id" in text and "Given / When / Then" in text and "trace.py" in text


def test_every_skill_is_listed_in_agents_md():
    agents = (ROOT / "AGENTS.md").read_text()
    for d in SKILLS.iterdir():
        if (d / "SKILL.md").exists():
            assert f"`{d.name}`" in agents, f"{d.name} is not listed in AGENTS.md §10"
