"""The Learning lane: Seva's bounded, recursive self-learning loop for one NGO (ADR-030).

One cycle:
  1. Rank proposal kinds by how earlier proposals of that kind fared (the recursive step, REQ-LRN-007).
  2. Turn evidence into up to PER_CYCLE typed proposals (REQ-LRN-002).
  3. Check every proposal against the hard limits in code before anything else (REQ-LRN-003, REQ-LRN-008).
  4. Replay old vs new against held-out simulated runs and the safety checks (REQ-LRN-004).
  5. Sensitive artefacts stop here and wait for the NGO admin (REQ-LRN-006).
  6. Everything else is tried on a small slice with a no-show guard: adopt, keep unproven, lose, or roll back
     (REQ-LRN-005).
  7. Record each proposal's fate, then let the loop tune its own thresholds inside fixed bounds.

Every adoption bumps the NGO's config version, is audited and logged, and can be reverted in one step by the
admin (REQ-LRN-009). Admins can pause the loop (REQ-LRN-010). The evidence comes from the deterministic
simulator in domain/learning.py and is labelled simulated everywhere.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..domain import learning as L
from ..models import Agency, LearningProposal, LearningState
from . import learning_limits, steward
from .timeline import audit, log

ACTOR = "agent:learning"
REVERTIBLE = ("adopted", "accepted")
# Settings Seva's agents read today. The others are learned and versioned but wait for the feature that uses
# them (reminders, reliability in matching), so the screen says so instead of implying an effect.
LIVE_SETTINGS = ("offer_expiry_hours",)


class LearningError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _slug(s: Session, agency_id: uuid.UUID) -> str:
    a = s.get(Agency, agency_id)
    if a is None:
        raise LearningError("Unknown organization.", 404)
    return a.slug


def state(s: Session, agency_id: uuid.UUID) -> LearningState:
    st = s.get(LearningState, agency_id)
    if st is None:
        st = LearningState(agency_id=agency_id, config=dict(L.DEFAULT_CONFIG), config_version=1,
                           loop_settings=dict(L.DEFAULT_LOOP), kind_stats={}, cycle=0, paused=False)
        s.add(st)
        s.flush()
    return st


def active_config(s: Session, agency_id: uuid.UUID) -> dict:
    """What the NGO's agents should use now: defaults overlaid with everything the loop or the admin adopted."""
    return {**L.DEFAULT_CONFIG, **state(s, agency_id).config}


def _count(st: LearningState, kind: str, fate: str) -> None:
    stats = {k: dict(v) for k, v in (st.kind_stats or {}).items()}
    stats.setdefault(kind, {})
    stats[kind][fate] = int(stats[kind].get(fate, 0)) + 1
    st.kind_stats = stats


def _proposals(s: Session, agency_id: uuid.UUID) -> list[LearningProposal]:
    return list(s.execute(select(LearningProposal).where(LearningProposal.agency_id == agency_id)
                          .order_by(LearningProposal.created_at, LearningProposal.cycle)).scalars())


def run_cycle(s: Session, agency_id: uuid.UUID, actor: str = ACTOR) -> list[LearningProposal]:
    st = state(s, agency_id)
    if st.paused:
        raise LearningError("Learning is paused for this organization.", 409)
    slug = _slug(s, agency_id)
    st.cycle += 1
    cycle = st.cycle
    pop = L.population(slug)
    quiet = steward.current_policy(s, agency_id).rules.get("quiet_hours_ist")
    loop = {**L.DEFAULT_LOOP, **(st.loop_settings or {})}
    history = _proposals(s, agency_id)
    picked: list[tuple[str, float, dict]] = []
    for kind, score in L.rank_kinds(st.kind_stats or {}):
        if len(picked) >= L.PER_CYCLE:
            break
        tried = [{"new": p.new, "status": p.status} for p in history if p.kind == kind]
        cand = L.candidate(kind, st.config, pop, tried)
        if cand:
            picked.append((kind, score, cand))

    made: list[LearningProposal] = []
    fates: list[str] = []
    for kind, score, cand in picked:
        k = L.KINDS[kind]
        old = {key: st.config.get(key) for key in cand["new"] if key in st.config}
        change = {"artefact": k.artefact, "scope": "agency", "agency_id": str(agency_id),
                  "evidence_agencies": [str(agency_id)], "old": old, "new": cand["new"]}
        row = LearningProposal(agency_id=agency_id, cycle=cycle, kind=kind, artefact=k.artefact, scope="agency",
                               old=old, new=cand["new"], evidence=cand["evidence"], expected=cand["expected"],
                               rank_score=score, replay={}, slice={}, created_by=actor, created_at=now(s))
        problems = learning_limits.check_change(change)
        if problems:
            row.status, row.reason_code, row.reason = "rejected", "limits", " ".join(problems)
            audit(s, scope="agency", agency_id=agency_id, actor="agent:steward", action="learning.refused",
                  details={"kind": kind, "artefact": k.artefact, "reason": row.reason})
        else:
            new_cfg = {**st.config, **cand["new"]}
            rep = L.replay(kind, st.config, new_cfg, pop, L.seed_of(slug, "replay", cycle, kind), loop, quiet)
            row.replay = rep
            if rep["code"] != "passed":
                row.status, row.reason_code = "rejected", rep["code"]
                row.reason = ("Would message volunteers during quiet hours." if rep["code"] == "quiet_hours"
                              else rep["comparison"]["reason"])
            elif learning_limits.needs_owner(change):
                row.status, row.reason_code = "needs_owner", "owner"
                row.reason = "A default setting: the organization's admin decides."
            else:
                sl = L.slice_trial(kind, st.config, new_cfg, pop, L.seed_of(slug, "live", cycle, kind), loop)
                row.slice = sl
                row.status = row.reason_code = sl["code"]
                row.reason = sl["guard"]["reason"] if sl["code"] == "rolled_back" else sl["comparison"]["reason"]
                if sl["code"] == "adopted":
                    st.config = new_cfg
                    st.config_version += 1
                    row.config_version = st.config_version
        s.add(row)
        s.flush()
        _count(st, kind, row.status)
        fates.append(row.status)
        made.append(row)
        if row.status in ("adopted", "rolled_back"):
            audit(s, scope="agency", agency_id=agency_id, actor=actor, action=f"learning.{row.status}",
                  target=str(row.id), details={"kind": kind, "old": old, "new": cand["new"],
                                               "config_version": st.config_version})
        log(s, "learning", f"Learning cycle {cycle}: {kind} {row.status}", agency_id=agency_id, lane="learning",
            data={"proposal": str(row.id), "kind": kind, "status": row.status, "simulated": True})

    tuning = L.tune_settings(loop, fates, learning_limits.LOOP_BOUNDS)
    if tuning:
        new_loop = {**loop, **{key: v[1] for key, v in tuning.items()}}
        problems = learning_limits.check_loop_settings(new_loop)
        row = LearningProposal(agency_id=agency_id, cycle=cycle, kind="loop_settings", artefact="loop_settings",
                               scope="agency", old={key: v[0] for key, v in tuning.items()},
                               new={key: v[1] for key, v in tuning.items()},
                               evidence={"fates": fates, "bounds": {key: list(learning_limits.LOOP_BOUNDS[key])
                                                                    for key in tuning}},
                               expected="", replay={}, slice={}, created_by=actor, created_at=now(s),
                               reason_code=",".join(v[2] for v in tuning.values()))
        if problems:
            row.status, row.reason = "rejected", " ".join(problems)
        else:
            st.loop_settings = new_loop
            row.status = "adopted"
        s.add(row)
        made.append(row)
        audit(s, scope="agency", agency_id=agency_id, actor=actor, action="learning.loop_settings",
              details={"old": row.old, "new": row.new, "status": row.status})
    st.updated_at = now(s)
    s.flush()
    return made


def _get(s: Session, agency_id: uuid.UUID, pid: uuid.UUID) -> LearningProposal:
    row = s.get(LearningProposal, pid)
    if row is None or row.agency_id != agency_id:
        raise LearningError("Proposal not found.", 404)
    return row


def revert(s: Session, agency_id: uuid.UUID, pid: uuid.UUID, actor: str) -> LearningProposal:
    """Put back what an adopted change replaced, in one step. Refused if a later change already moved the same
    setting: revert that one first, so nothing is silently undone."""
    st = state(s, agency_id)
    row = _get(s, agency_id, pid)
    if row.status not in REVERTIBLE:
        raise LearningError("Only an adopted change can be reverted.", 409)
    target = st.loop_settings if row.kind == "loop_settings" else st.config
    if any(target.get(k) != v for k, v in row.new.items()):
        raise LearningError("A later change replaced this setting. Revert that one first.", 409)
    restored = {**target, **row.old}
    if row.kind == "loop_settings":
        st.loop_settings = restored
    else:
        st.config = restored
        st.config_version += 1
    row.status, row.decided_by, row.decided_at = "reverted", actor, now(s)
    audit(s, scope="agency", agency_id=agency_id, actor=actor, action="learning.reverted", target=str(row.id),
          details={"kind": row.kind, "restored": row.old, "config_version": st.config_version})
    log(s, "learning", f"Reverted {row.kind}", agency_id=agency_id, lane="learning",
        data={"proposal": str(row.id), "kind": row.kind, "status": "reverted"})
    s.flush()
    return row


def decide(s: Session, agency_id: uuid.UUID, pid: uuid.UUID, choice: str, actor: str) -> LearningProposal:
    """The admin's answer to a sensitive proposal the loop may not adopt by itself (REQ-LRN-006)."""
    st = state(s, agency_id)
    row = _get(s, agency_id, pid)
    if row.status != "needs_owner":
        raise LearningError("This proposal is not waiting for a decision.", 409)
    if choice == "accept":
        st.config = {**st.config, **row.new}
        st.config_version += 1
        row.status, row.config_version = "accepted", st.config_version
    elif choice == "dismiss":
        row.status = "dismissed"
    else:
        raise LearningError("Choose accept or dismiss.")
    row.decided_by, row.decided_at = actor, now(s)
    _count(st, row.kind, row.status)
    audit(s, scope="agency", agency_id=agency_id, actor=actor, action=f"learning.{row.status}", target=str(row.id),
          details={"kind": row.kind, "new": row.new})
    s.flush()
    return row


def set_paused(s: Session, agency_id: uuid.UUID, paused: bool, actor: str) -> LearningState:
    """Pausing stops new proposals and rollouts for this NGO only; it reverts nothing (REQ-LRN-010)."""
    st = state(s, agency_id)
    if st.paused != paused:
        st.paused = paused
        st.paused_by, st.paused_at = (actor, now(s)) if paused else ("", None)
        audit(s, scope="agency", agency_id=agency_id, actor=actor,
              action="learning.paused" if paused else "learning.resumed")
    s.flush()
    return st


def _impact(slug: str, cfg: dict) -> dict:
    """Simulated reply and attendance rates with the starting defaults and with today's configuration, on the
    same fixed simulated window."""
    pop = L.population(slug)
    start, current = L.simulate([L.DEFAULT_CONFIG, {**L.DEFAULT_CONFIG, **cfg}], pop, L.seed_of(slug, "impact"),
                                1000)

    def rates(c: L.Counts) -> dict:
        return {"reply_rate": round(c.replies / c.offers, 3),
                "attendance_rate": round(c.attended / c.accepted, 3) if c.accepted else None,
                "no_show_rate": round(c.no_shows / c.accepted, 3) if c.accepted else None}

    return {"start": rates(start), "now": rates(current)}


def proposal_out(p: LearningProposal) -> dict:
    return {"id": str(p.id), "cycle": p.cycle, "kind": p.kind, "artefact": p.artefact, "scope": p.scope,
            "old": p.old, "new": p.new, "evidence": p.evidence, "expected": p.expected, "rank_score": p.rank_score,
            "status": p.status, "reason_code": p.reason_code, "reason": p.reason, "replay": p.replay,
            "slice": p.slice, "config_version": p.config_version, "simulated": p.simulated,
            "decided_by": p.decided_by, "decided_at": p.decided_at.isoformat() if p.decided_at else None,
            "created_at": p.created_at.isoformat()}


def overview(s: Session, agency_id: uuid.UUID) -> dict:
    st = state(s, agency_id)
    slug = _slug(s, agency_id)
    props = _proposals(s, agency_id)
    tally: dict[str, int] = {}
    for p in props:
        if p.kind != "loop_settings":
            tally[p.status] = tally.get(p.status, 0) + 1
    kinds = []
    for kind, score in L.rank_kinds(st.kind_stats or {}):
        st_k = (st.kind_stats or {}).get(kind, {})
        kinds.append({"kind": kind, "score": score, "artefact": L.KINDS[kind].artefact,
                      "tried": sum(int(v) for f, v in st_k.items() if f != "needs_owner"), "fates": st_k})
    pop = L.population(slug)
    return {"simulated": True, "paused": st.paused, "paused_by": st.paused_by, "cycle": st.cycle,
            "config": active_config(s, agency_id), "config_version": st.config_version,
            "defaults": L.DEFAULT_CONFIG, "live_settings": list(LIVE_SETTINGS),
            "loop_settings": {**L.DEFAULT_LOOP, **(st.loop_settings or {})},
            "loop_bounds": {k: list(v) for k, v in learning_limits.LOOP_BOUNDS.items() if k in L.DEFAULT_LOOP},
            "kinds": kinds, "tally": tally, "impact": _impact(slug, st.config),
            "population": {"kannada_share": pop.kannada_share, "peak_hour": round(pop.peak_mean)},
            "proposals": [proposal_out(p) for p in reversed(props)][:60]}
