"""Unit: the Passport summary counts only verified records and groups them (REQ-PAS-001)."""

from dataclasses import dataclass, field
from datetime import date

from app.domain.passport import summarise


@dataclass
class R:
    issuer_name: str
    verified_minutes: int
    status: str = "verified"
    cause: str = "education"
    skills: list[str] = field(default_factory=lambda: ["maths"])
    service_date: date = date(2026, 11, 7)


# Covers: REQ-PAS-001
def test_totals_by_organization_cause_skill_and_month():
    out = summarise([R("A", 120), R("B", 120, cause="environment", skills=["outdoor", "teaching"],
                                     service_date=date(2026, 12, 5)), R("A", 60, service_date=date(2026, 12, 12))])
    assert out["total_minutes"] == 300 and out["events"] == 3 and out["organizations"] == 2
    assert out["by_organization"] == [{"organization": "A", "minutes": 180}, {"organization": "B", "minutes": 120}]
    assert out["by_cause"][0] == {"name": "education", "minutes": 180}
    assert {x["name"]: x["minutes"] for x in out["by_skill"]} == {"maths": 180, "outdoor": 120, "teaching": 120}
    assert out["by_month"] == [{"month": "2026-11", "minutes": 120}, {"month": "2026-12", "minutes": 180}]


# Covers: REQ-PAS-001 REQ-PAS-005
def test_corrected_disputed_and_revoked_records_never_count():
    out = summarise([R("A", 120, status="superseded"), R("A", 90), R("A", 60, status="disputed"),
                     R("B", 45, status="revoked")])
    assert out["total_minutes"] == 90 and out["events"] == 1
    assert out["by_organization"] == [{"organization": "A", "minutes": 90}]


def test_ties_are_ordered_by_name_so_the_view_is_stable():
    out = summarise([R("Zeta", 60), R("Alpha", 60)])
    assert [o["organization"] for o in out["by_organization"]] == ["Alpha", "Zeta"]
    assert summarise([])["total_minutes"] == 0


def test_months_without_service_show_as_empty_months():
    out = summarise([R("A", 60, service_date=date(2026, 10, 3)), R("A", 30, service_date=date(2026, 12, 5))])
    assert out["by_month"] == [{"month": "2026-10", "minutes": 60}, {"month": "2026-11", "minutes": 0},
                               {"month": "2026-12", "minutes": 30}]
