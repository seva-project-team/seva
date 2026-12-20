"""Manager suggestions (ADR-021, REQ-AGT-010, REQ-SKL-005).

The Manager looks at this NGO's own outcomes and proposes a lane change with its evidence. The Steward checks the
change first: a change that would widen authority, budgets, audiences or consent is denied and logged, and the owner
never sees it. The NGO's admin accepts, edits or dismisses the rest. An accepted change becomes a new version that
lanes use from their next run, and it can be rolled back. Accept, edit and dismiss counts per lane feed Insights.

Two kinds of change exist today, both data-only and versioned:
* ``skill_wording`` – the communications lane's wording for one skill (a new skill version).
* ``lane_model`` – which AI model and effort one lane uses (a new AI settings version).

Everything here is deterministic: the Manager's evidence comes from counts and the statistics module, not a model.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import now
from ..models import AiCall, AiSettingsVersion, ManagerSuggestion, OutcomeSignal, SkillVersion
from . import ai_config, learning_limits, metrics, outcomes, skills, stats
from .timeline import audit

KINDS = {"skill_wording": "skill_wording", "lane_model": "default_setting"}  # kind -> learning-limits artefact
SKILL_LANE = "communications"
MAX_PENDING_PER_LANE = 3  # ADR-021: suggestion volume is capped so owners aren't flooded
DISMISSED_QUIET_DAYS = 30  # a dismissed change is not suggested again for a month
FAILURE_WINDOW = timedelta(days=7)
FAILURE_MIN_CALLS = 10
FAILURE_RATE = 0.3
VISIBLE = ("pending", "accepted", "edited", "dismissed", "rolled_back")
SIGNAL = {"accept": "suggestion_accepted", "edit": "suggestion_edited", "dismiss": "suggestion_dismissed"}


class SuggestionError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def fingerprint(kind: str, lane: str, change: dict) -> str:
    return hashlib.sha256(json.dumps([kind, lane, change], sort_keys=True).encode()).hexdigest()


# ---------------------------------------------------------------- the Steward's check


def check(s: Session, agency_id: uuid.UUID, kind: str, lane: str, change: dict) -> list[str]:
    """Why this change may not be offered, in plain words. Empty means the owner may see it."""
    if kind not in KINDS:
        return [f"'{kind}' is not a kind of lane change the Manager may suggest."]
    problems = learning_limits.check_change({"artefact": KINDS[kind], "scope": "agency", "agency_id": str(agency_id),
                                             "evidence_agencies": [str(agency_id)], "new": change})
    if kind == "skill_wording":
        if lane != SKILL_LANE:
            problems.append("Skill wording belongs to the communications lane.")
        if change.get("skill_id") not in skills.SKILLS:
            problems.append("Unknown skill.")
        else:
            problems += skills.validate_body(skills.get(change["skill_id"]), change.get("body") or {})
        extra = set(change) - {"skill_id", "body"}
        if extra:
            problems.append(f"A wording change may only carry the skill and its text, not {', '.join(sorted(extra))}.")
    else:
        if lane not in ai_config.AI_LANES:
            problems.append("Unknown lane.")
        extra = set(change) - {"account_id", "model", "effort"}
        if extra:
            problems.append(f"A model change may only carry account, model and effort, not {', '.join(sorted(extra))}.")
        ok, why, _, _ = ai_config.check_choice(s, agency_id, change)
        if not ok:
            problems.append(why)
        elif not change.get("account_id"):
            problems.append("A model change must name one of this NGO's AI accounts.")
    return problems


# ---------------------------------------------------------------- proposing


def propose(s: Session, agency_id: uuid.UUID, *, lane: str, kind: str, title: str, change: dict, evidence: dict,
            by: str = "agent:manager") -> ManagerSuggestion | None:
    """Record a suggestion. Returns None when it would repeat a pending one, a recently dismissed one, or exceed
    the per-lane cap. A change the Steward refuses is stored as denied (audited) and never shown."""
    fp = fingerprint(kind, lane, change)
    t = now(s)
    repeat = s.execute(select(ManagerSuggestion.id).where(
        ManagerSuggestion.agency_id == agency_id, ManagerSuggestion.fingerprint == fp,
        (ManagerSuggestion.status.in_(["pending", "denied"]))
        | ((ManagerSuggestion.status == "dismissed")
           & (ManagerSuggestion.decided_at > t - timedelta(days=DISMISSED_QUIET_DAYS))))).first()
    if repeat:
        return None
    problems = check(s, agency_id, kind, lane, change)
    if not problems:
        pending = s.execute(select(func.count()).select_from(ManagerSuggestion).where(
            ManagerSuggestion.agency_id == agency_id, ManagerSuggestion.lane == lane,
            ManagerSuggestion.status == "pending")).scalar()
        if pending >= MAX_PENDING_PER_LANE:
            return None
    row = ManagerSuggestion(agency_id=agency_id, lane=lane, kind=kind, title=title[:300], change=change,
                            evidence=evidence, fingerprint=fp, status="denied" if problems else "pending",
                            steward_reason=" ".join(problems), created_by=by)
    s.add(row)
    s.flush()
    if problems:
        audit(s, scope="agency", agency_id=agency_id, actor="agent:steward", action="suggestion.denied",
              target=str(row.id), details={"lane": lane, "kind": kind, "reason": row.steward_reason})
        outcomes.record(s, agency_id=agency_id, signal="steward_denial", dedupe_key=f"msugg-denied:{row.id}",
                        lane=lane, data={"rule": "manager_suggestion", "kind": kind})
    else:
        audit(s, scope="agency", agency_id=agency_id, actor=by, action="suggestion.proposed", target=str(row.id),
              details={"lane": lane, "kind": kind})
    return row


# ---------------------------------------------------------------- the owner's answer


def _apply(s: Session, row: ManagerSuggestion, change: dict, actor: str) -> dict:
    if row.kind == "skill_wording":
        v = skills.save_version(s, row.agency_id, change["skill_id"], change["body"], actor,
                                note=f"From Manager suggestion: {row.title}"[:300], source="manager",
                                evidence={"suggestion": str(row.id), **row.evidence})
        return {"skill_id": change["skill_id"], "skill_version": v.version}
    latest = ai_config.latest_settings(s, row.agency_id)
    lanes = dict(latest.lanes or {}) if latest else {}
    previous = lanes.get(row.lane)
    lanes[row.lane] = {"account_id": change["account_id"], "model": change["model"],
                       "effort": change.get("effort") or "provider_default"}
    v = ai_config.next_version(s, row.agency_id)
    s.add(AiSettingsVersion(agency_id=row.agency_id, version=v, default=latest.default if latest else {},
                            lanes=lanes, fallback=latest.fallback if latest else {},
                            allow_run_override=latest.allow_run_override if latest else False,
                            created_by=f"Manager suggestion ({actor})"))
    s.flush()
    return {"settings_version": v, "previous": previous}


def decide(s: Session, agency_id: uuid.UUID, suggestion_id: uuid.UUID, choice: str, actor: str,
           change: dict | None = None) -> ManagerSuggestion:
    """accept | edit (accept a changed version, re-checked by the Steward) | dismiss."""
    row = s.get(ManagerSuggestion, suggestion_id)
    if not row or row.agency_id != agency_id or row.status == "denied":
        raise SuggestionError("Suggestion not found.", 404)
    if row.status != "pending":
        raise SuggestionError(f"This suggestion is already {row.status.replace('_', ' ')}.", 409)
    if choice not in SIGNAL:
        raise SuggestionError("Choose accept, edit or dismiss.")
    if choice != "dismiss":
        final = change if choice == "edit" else row.change
        if choice == "edit" and not change:
            raise SuggestionError("Send the edited change.")
        problems = check(s, agency_id, row.kind, row.lane, final or {})
        if problems:
            raise SuggestionError(" ".join(problems), 422)
        row.applied = {**_apply(s, row, final, actor), "change": final}
    row.status = {"accept": "accepted", "edit": "edited", "dismiss": "dismissed"}[choice]
    row.decided_by, row.decided_at = actor, now(s)
    outcomes.record(s, agency_id=agency_id, signal=SIGNAL[choice], dedupe_key=f"msugg:{row.id}:{choice}",
                    lane=row.lane, subject=f"msugg:{row.id}",
                    skill_id=(row.change.get("skill_id", "") if row.kind == "skill_wording" else ""),
                    data={"kind": row.kind})
    audit(s, scope="agency", agency_id=agency_id, actor=actor, action=f"suggestion.{row.status}", target=str(row.id),
          details={"lane": row.lane, "kind": row.kind})
    s.flush()
    return row


def rollback(s: Session, agency_id: uuid.UUID, suggestion_id: uuid.UUID, actor: str) -> ManagerSuggestion:
    """Undo an accepted suggestion: the lane goes back to what it used before."""
    row = s.get(ManagerSuggestion, suggestion_id)
    if not row or row.agency_id != agency_id or row.status not in ("accepted", "edited"):
        raise SuggestionError("Only an accepted suggestion can be rolled back.", 409)
    if row.kind == "skill_wording":
        skill_id = row.applied["skill_id"]
        active = s.execute(select(SkillVersion).where(SkillVersion.agency_id == agency_id,
                                                      SkillVersion.skill_id == skill_id,
                                                      SkillVersion.status == "active")).scalar_one_or_none()
        if not active or active.version != row.applied["skill_version"]:
            raise SuggestionError("The wording has changed since; roll back from the skill's history instead.", 409)
        skills.rollback(s, agency_id, skill_id, actor)
    else:
        latest = ai_config.latest_settings(s, agency_id)
        lanes = dict(latest.lanes or {})
        if row.applied.get("previous"):
            lanes[row.lane] = row.applied["previous"]
        else:
            lanes.pop(row.lane, None)
        s.add(AiSettingsVersion(agency_id=agency_id, version=ai_config.next_version(s, agency_id),
                                default=latest.default, lanes=lanes, fallback=latest.fallback,
                                allow_run_override=latest.allow_run_override,
                                created_by=f"Rollback of a Manager suggestion ({actor})"))
    row.status, row.decided_by, row.decided_at = "rolled_back", actor, now(s)
    audit(s, scope="agency", agency_id=agency_id, actor=actor, action="suggestion.rolled_back", target=str(row.id),
          details={"lane": row.lane, "kind": row.kind})
    s.flush()
    return row


def rates(s: Session) -> list[dict]:
    """Accept, edit and dismiss counts per lane, with the accept rate and its 95% range (caller's agency)."""
    rows = s.execute(select(OutcomeSignal.lane, OutcomeSignal.signal, func.count(func.distinct(OutcomeSignal.subject)))
                     .where(OutcomeSignal.signal.in_(list(SIGNAL.values())), OutcomeSignal.subject.like("msugg:%"))
                     .group_by(OutcomeSignal.lane, OutcomeSignal.signal)).all()
    by_lane: dict[str, dict] = {}
    for lane, signal, n in rows:
        by_lane.setdefault(lane, {"accepted": 0, "edited": 0, "dismissed": 0})[signal.split("_")[1]] = int(n)
    out = []
    for lane, c in sorted(by_lane.items()):
        answered = c["accepted"] + c["edited"] + c["dismissed"]
        low, high = stats.wilson(c["accepted"] + c["edited"], answered)
        out.append({"lane": lane, **c, "answered": answered,
                    "accept_rate": stats.rate(c["accepted"] + c["edited"], answered),
                    "ci": [round(low, 4), round(high, 4)]})
    return out


# ---------------------------------------------------------------- the Manager looking at evidence


def _skill_suggestions(s: Session, agency_id: uuid.UUID) -> list[ManagerSuggestion]:
    """When this NGO's own wording gets clearly fewer replies than the platform wording, suggest going back."""
    out = []
    active = s.execute(select(SkillVersion).where(SkillVersion.agency_id == agency_id,
                                                  SkillVersion.status == "active")).scalars().all()
    for row in active:
        base = skills.get(row.skill_id)
        cmp = metrics.compare_skill_versions(s, row.skill_id, row.version, base.version, metric="reply_rate")
        if cmp["verdict"] != "b_better":
            continue
        title = (f"Use Seva's standard wording for '{base.task}' again: it gets more replies "
                 f"({cmp['rate_b']:.0%} vs {cmp['rate_a']:.0%}).")
        sug = propose(s, agency_id, lane=SKILL_LANE, kind="skill_wording", title=title,
                      change={"skill_id": row.skill_id, "body": dict(base.body)},
                      evidence={"metric": "reply_rate", **cmp})
        if sug:
            out.append(sug)
    return out


def _model_suggestions(s: Session, agency_id: uuid.UUID) -> list[ManagerSuggestion]:
    """When a lane's model fails often this week and the NGO has a working fallback, suggest switching to it."""
    latest = ai_config.latest_settings(s, agency_id)
    if not latest or not (latest.fallback or {}).get("account_id"):
        return []
    since = now(s) - FAILURE_WINDOW
    rows = s.execute(select(AiCall.lane, func.count(), func.count().filter(AiCall.ok.is_(False)))
                     .where(AiCall.agency_id == agency_id, AiCall.at >= since)
                     .group_by(AiCall.lane)).all()
    fb = {k: latest.fallback[k] for k in ("account_id", "model", "effort") if k in latest.fallback}
    out = []
    for lane, calls, failed in rows:
        if lane not in ai_config.AI_LANES or calls < FAILURE_MIN_CALLS or failed / calls < FAILURE_RATE:
            continue
        current = (latest.lanes or {}).get(lane) or latest.default or {}
        if current.get("model") == fb.get("model") and current.get("account_id") == fb.get("account_id"):
            continue
        title = (f"Let the {lane} lane use the fallback model {fb.get('model')}: {failed} of {calls} model calls "
                 f"failed in the last 7 days.")
        sug = propose(s, agency_id, lane=lane, kind="lane_model", title=title, change=fb,
                      evidence={"metric": "model_failure_rate", "failed": int(failed), "calls": int(calls),
                                "window_days": FAILURE_WINDOW.days, "rate": round(failed / calls, 3)})
        if sug:
            out.append(sug)
    return out


def sweep(s: Session, agency_id: uuid.UUID) -> list[ManagerSuggestion]:
    """One look at the evidence. Returns the suggestions created (pending or denied)."""
    return _skill_suggestions(s, agency_id) + _model_suggestions(s, agency_id)


def visible(s: Session) -> list[ManagerSuggestion]:
    return s.execute(select(ManagerSuggestion).where(ManagerSuggestion.status.in_(VISIBLE))
                     .order_by(ManagerSuggestion.created_at.desc()).limit(100)).scalars().all()
