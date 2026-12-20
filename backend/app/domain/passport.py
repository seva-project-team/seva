"""Passport summary (ADR-018, REQ-PAS-001): pure functions over a volunteer's service records.

Only `verified` records count. Superseded (corrected), disputed and revoked records stay in the list as lineage
but never add to a total, so a correction can't double-count hours.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Any

COUNTED = "verified"


def _ranked(totals: dict[str, int]) -> list[dict[str, Any]]:
    # most minutes first; ties by name so the order is stable
    return [{"name": k, "minutes": v} for k, v in sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))]


def _months(by_month: dict[str, int]) -> list[str]:
    """Every month from the first to the last with service, so gaps show as empty months."""
    if not by_month:
        return []
    keys = sorted(by_month)
    y, m = map(int, keys[0].split("-"))
    out = []
    while f"{y:04d}-{m:02d}" <= keys[-1]:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def summarise(records: Iterable[Any]) -> dict[str, Any]:
    """Totals by organization, cause, skill and month from records with issuer_name, cause, skills,
    service_date, verified_minutes and status. A record with several skills counts its minutes for each skill."""
    by_org: dict[str, int] = defaultdict(int)
    by_cause: dict[str, int] = defaultdict(int)
    by_skill: dict[str, int] = defaultdict(int)
    by_month: dict[str, int] = defaultdict(int)
    total = events = 0
    for r in records:
        if r.status != COUNTED:
            continue
        m = int(r.verified_minutes)
        total += m
        events += 1
        by_org[r.issuer_name] += m
        by_cause[r.cause or "other"] += m
        for sk in r.skills or []:
            by_skill[sk] += m
        by_month[f"{r.service_date:%Y-%m}"] += m
    return {
        "total_minutes": total,
        "events": events,
        "organizations": len(by_org),
        "by_organization": [{"organization": x["name"], "minutes": x["minutes"]} for x in _ranked(by_org)],
        "by_cause": _ranked(by_cause),
        "by_skill": _ranked(by_skill),
        "by_month": [{"month": k, "minutes": by_month.get(k, 0)} for k in _months(by_month)],
    }
