"""Insights → Learning metrics (ADR-024, ADR-030). Numbers come from stored outcome records, never a model.

NGO staff see their own organization only (row-level security). Platform reviewers see k-anonymised rollups
that need at least `metrics.MIN_AGENCIES` agencies, never one agency's figure.
"""

from __future__ import annotations

import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select

from ..clock import now
from ..engine import impact, metrics, outcomes, skills, stats
from ..models import OutcomeSignal
from .deps import Ctx, require_csrf, reviewer, staff_db

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])


@router.get("/agency/insights/learning")
def learning_metrics(days: int = Query(30, ge=1, le=365), db=Depends(staff_db, scope="function")):
    """Every named metric with its definition version and 95% interval, the funnel, and per-skill rates."""
    ctx, s = db
    since = now(s) - timedelta(days=days)
    return {"days": days, "min_sample": stats.MIN_SAMPLE,
            "definitions": [{"metric": m.name, "version": m.version, "title": m.title, "description": m.description,
                             "better": m.better, "guard": m.guard} for m in metrics.METRICS.values()],
            "metrics": metrics.compute(s, since), "funnel": metrics.funnel(s, since),
            "skills": outcomes.skill_summary(s)}


@router.get("/agency/insights/impact")
def impact_summary(db=Depends(staff_db, scope="function")):
    """Fill rate per activity, show-up rate, verified hours by month, pending decisions (REQ-INS-001)."""
    ctx, s = db
    return impact.summary(s)


@router.get("/agency/insights/impact/records")
def impact_records(kind: str = Query(..., pattern="^(fill|show_up|hours|decisions)$"), shift: uuid.UUID | None = None,
                   month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"), db=Depends(staff_db, scope="function")):
    """The records behind one number; the count always matches the figure (REQ-INS-002)."""
    ctx, s = db
    try:
        rows = impact.records(s, kind, shift_id=shift, month=month)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    return {"kind": kind, "count": len(rows), "records": rows}


@router.get("/agency/insights/daily")
def daily(days: int = Query(14, ge=1, le=90), db=Depends(staff_db, scope="function")):
    ctx, s = db
    return metrics.daily(s, days)


@router.get("/agency/insights/compare")
def compare(skill: str, a: int, b: int, metric: str = "acceptance_rate", db=Depends(staff_db, scope="function")):
    """A/B view of two versions of a skill: rates with intervals, p-value, probability B is better, verdict."""
    ctx, s = db
    try:
        skills.get(skill)
    except skills.SkillError as e:
        raise HTTPException(400, str(e)) from e
    if metric not in ("acceptance_rate", "reply_rate"):
        raise HTTPException(400, "Compare acceptance_rate or reply_rate.")
    return metrics.compare_skill_versions(s, skill, a, b, metric)


@router.get("/agency/insights/outcomes")
def outcome_rows(run_id: uuid.UUID | None = None, db=Depends(staff_db, scope="function")):
    """The raw outcome records (opaque subjects and numbers only), newest first."""
    ctx, s = db
    q = select(OutcomeSignal).order_by(OutcomeSignal.id.desc()).limit(200)
    if run_id:
        q = q.where(OutcomeSignal.run_id == run_id)
    return [{"signal": o.signal, "value": o.value, "lane": o.lane, "run_id": str(o.run_id) if o.run_id else None,
             "skill": o.skill_id, "skill_version": o.skill_version, "subject": o.subject, "data": o.data,
             "at": o.at.isoformat()} for o in s.execute(q).scalars()]


@router.get("/platform/insights/rollup")
def platform_rollup(metric: str = "acceptance_rate", ctx: Ctx = Depends(reviewer)):
    if metric not in ("acceptance_rate", "reply_rate"):
        raise HTTPException(400, "Roll up acceptance_rate or reply_rate.")
    agg = metrics.platform_rollup(metric)
    return {"metric": metric, "min_agencies": metrics.MIN_AGENCIES, "rollup": agg,
            "note": None if agg else f"Shown only when at least {metrics.MIN_AGENCIES} organizations have enough data."}
