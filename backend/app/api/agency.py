"""NGO workspace for coordinators and administrators. Every query is scoped to the one NGO."""

from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..clock import now
from ..domain import matching, staffing
from ..domain import placement as P
from ..domain.checkin import OPENS_BEFORE, CheckinError
from ..domain.sharing import SharingError
from ..engine import booking, broker, checkin, deadletter, goal, invitations, lifecycle, offline, sharing, suggestions
from ..engine import decisions as D
from ..engine.manager import start_run_for_shift
from ..models import (
    ActivityLog,
    Agency,
    AiCall,
    Application,
    Attendance,
    Commitment,
    Decision,
    LaneTask,
    Membership,
    Offer,
    Opportunity,
    Outbox,
    ServiceRecord,
    Shift,
    WorkflowRun,
)
from .deps import admin_db, require_csrf, staff_db

router = APIRouter(prefix="/api/agency", dependencies=[Depends(require_csrf)])


def iso(dt):
    return dt.isoformat() if dt else None


def actor(ctx) -> P.Actor:
    return P.Actor(f"user:{ctx.user.id}", ctx.user.id)


@router.get("/overview")
def overview(db=Depends(staff_db, scope="function")):
    ctx, s = db
    a = s.get(Agency, ctx.agency_id)
    shifts = s.execute(select(Shift, Opportunity).join(Opportunity, Opportunity.id == Shift.opportunity_id)
                       .where(Shift.starts_at >= now(s)).order_by(Shift.starts_at).limit(10)).all()
    upcoming = []
    for sh, o in shifts:
        conf = s.execute(select(func.count()).select_from(Commitment).where(
            Commitment.shift_id == sh.id, Commitment.status == "confirmed")).scalar()
        upcoming.append({"shift_id": str(sh.id), "title": o.title, "starts_at": iso(sh.starts_at),
                         "ends_at": iso(sh.ends_at), "confirmed": conf, "capacity": sh.capacity,
                         "status": o.status, "booking": booking.status(s, sh)["state"]})
    pending = s.execute(select(Decision).where(Decision.status == "pending")).scalars().all()
    requests = s.execute(select(func.count()).select_from(Membership).where(Membership.status == "requested")).scalar()
    attention = s.execute(select(func.count()).select_from(Outbox).where(Outbox.status.in_(["blocked", "dead"]))
                          ).scalar()
    return {"agency": {"id": str(a.id), "name": a.name, "state": a.state, "verification": a.verification},
            "upcoming": upcoming,
            "needs_input": {"decisions": [{"id": str(d.id), "title": d.title} for d in pending],
                            "membership_requests": requests, "blocked_actions": attention,
                            "dead_letter": len(deadletter.items(s))},
            "verified_minutes": P.verified_minutes_total(s)}


# ---------------------------------------------------------------- opportunities & shifts


class ShiftIn(BaseModel):
    starts_at: datetime
    ends_at: datetime
    capacity: int = Field(ge=1, le=500)


class OpportunityIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    cause: str = ""
    skills: list[str] = []
    languages: list[str] = []
    mode: str = Field("onsite", pattern="^(onsite|remote)$")
    area: str = ""
    venue_private: str = ""
    visibility: str = Field("public", pattern="^(public|members|invite)$")
    offer_policy: str = Field("auto", pattern="^(auto|manual)$")
    shifts: list[ShiftIn] = []
    publish: bool = False


class GoalIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)


@router.post("/goals/parse")
def parse_goal(body: GoalIn, db=Depends(staff_db, scope="function")):
    """Goal composer (REQ-UIX-005): deterministic rules turn the goal into a draft the coordinator edits.
    Nothing is created here; the edited draft goes to POST /opportunities."""
    ctx, s = db
    return goal.parse(body.text, now(s))


@router.get("/opportunities")
def opportunities(db=Depends(staff_db, scope="function")):
    ctx, s = db
    out = []
    for o in s.execute(select(Opportunity).order_by(Opportunity.created_at.desc())).scalars():
        shifts = s.execute(select(Shift).where(Shift.opportunity_id == o.id).order_by(Shift.starts_at)).scalars()
        out.append({"id": str(o.id), "title": o.title, "status": o.status, "visibility": o.visibility,
                    "mode": o.mode, "area": o.area, "cause": o.cause, "skills": o.skills,
                    "offer_policy": o.offer_policy,
                    "shifts": [{"id": str(sh.id), "starts_at": iso(sh.starts_at), "ends_at": iso(sh.ends_at),
                                "capacity": sh.capacity, "status": sh.status,
                                "confirmed": s.execute(select(func.count()).select_from(Commitment).where(
                                    Commitment.shift_id == sh.id, Commitment.status == "confirmed")).scalar()}
                               for sh in shifts]})
    return out


@router.post("/opportunities")
def create_opportunity(body: OpportunityIn, db=Depends(staff_db, scope="function")):
    ctx, s = db
    data = body.model_dump(exclude={"shifts", "publish"})
    o = Opportunity(agency_id=ctx.agency_id, created_by=ctx.user.id, status="draft", **data)
    s.add(o)
    s.flush()
    for sh in body.shifts:
        if sh.ends_at <= sh.starts_at:
            raise HTTPException(400, "A shift must end after it starts.")
        s.add(Shift(agency_id=ctx.agency_id, opportunity_id=o.id, starts_at=sh.starts_at, ends_at=sh.ends_at,
                    capacity=sh.capacity))
    s.flush()
    if body.publish:
        P.publish(s, o.id, actor(ctx))
    return {"id": str(o.id), "status": o.status}


@router.post("/opportunities/{oid}/publish")
def publish(oid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    o = P.publish(s, oid, actor(ctx))
    return {"status": o.status}


@router.post("/opportunities/{oid}/close")
def close(oid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    o = s.get(Opportunity, oid)
    if not o:
        raise HTTPException(404, "Not found.")
    o.status = "closed"
    return {"status": "closed"}


@router.get("/shifts/{sid}")
def shift_detail(sid: uuid.UUID, db=Depends(staff_db, scope="function")):
    """The roster: only this NGO's own records. Marketplace volunteers stay anonymous until they accept."""
    ctx, s = db
    sh = s.get(Shift, sid)
    if not sh:
        raise HTTPException(404, "Not found.")
    o = s.get(Opportunity, sh.opportunity_id)
    apps = s.execute(select(Application).where(Application.shift_id == sid).order_by(Application.created_at)
                     ).scalars().all()
    offers = {x.application_id: x for x in s.execute(select(Offer).where(Offer.shift_id == sid)).scalars()}
    commits = {c.application_id: c for c in s.execute(select(Commitment).where(Commitment.shift_id == sid)).scalars()}
    att = {a.commitment_id: a for a in s.execute(select(Attendance).where(Attendance.shift_id == sid)).scalars()}
    checked = checkin.for_shift(s, sid)
    people = []
    for a in apps:
        c = commits.get(a.id)
        name = a.shared_profile.get("display_name", "Volunteer")
        if a.source == "invitation" and not c and "Marketplace" in name:
            name = "Marketplace volunteer (anonymous until they accept)"
        people.append({
            "application_id": str(a.id), "name": name, "skills": a.shared_profile.get("skills", []),
            "source": a.source, "status": a.status, "match_reason": a.match_reason,
            "offer_status": offers[a.id].status if a.id in offers else None,
            "commitment_id": str(c.id) if c else None, "commitment_status": c.status if c else None,
            "attendance": ({"status": att[c.id].status, "minutes": att[c.id].minutes} if c and c.id in att else None),
            "checkin": checked.get(c.id) if c else None,  # the volunteer's own "I'm here"; not hours
        })
    run = s.execute(select(WorkflowRun).where(WorkflowRun.shift_id == sid).order_by(WorkflowRun.created_at.desc())
                    ).scalars().first()
    return {"shift": {"id": str(sh.id), "starts_at": iso(sh.starts_at), "ends_at": iso(sh.ends_at),
                      "capacity": sh.capacity, "status": sh.status, "started": now(s) >= sh.starts_at,
                      "checkin_open": sh.starts_at - OPENS_BEFORE <= now(s) < sh.ends_at,
                      "booking": booking.status(s, sh)},
            "opportunity": {"id": str(o.id), "title": o.title, "status": o.status, "offer_policy": o.offer_policy,
                            "visibility": o.visibility, "venue_private": o.venue_private},
            "people": people, "run_id": str(run.id) if run else None}


@router.get("/shifts/{sid}/matches")
def shift_matches(sid: uuid.UUID, db=Depends(staff_db, scope="function")):
    """Suggested people for an open shift, best first, with the factors behind each rank (REQ-MKT-003).

    Members are named as they shared themselves with this NGO; marketplace volunteers stay anonymous until they
    accept. Nobody's absence is explained: a clash with another NGO looks the same as not being suggested."""
    ctx, s = db
    sh = s.get(Shift, sid)  # RLS: another NGO's shift is simply not found
    if not sh:
        raise HTTPException(404, "Not found.")
    shared = {m.user_id: m.shared_profile for m in s.execute(select(Membership).where(
        Membership.agency_id == sh.agency_id, Membership.status == "active")).scalars()}
    out, market_no = [], 0
    for c in broker.match(sid, include_marketplace=True)[:10]:
        if c.member:
            name = (shared.get(c.user_id) or {}).get("display_name", "Volunteer")
        else:
            market_no += 1
            name = f"Marketplace volunteer {market_no}"
        out.append({"key": str(c.user_id) if c.member else f"market-{market_no}", "name": name, "member": c.member,
                    "score": c.score, "reason": c.reason,
                    "factors": [{"code": f.code, "text": f.text, "value": f.value, "points": round(f.points, 3)}
                                for f in c.factors]})
    return {"weights_version": matching.WEIGHTS_VERSION, "seats_open": max(0, sh.capacity - sum(
        1 for _ in s.execute(select(Commitment.id).where(Commitment.shift_id == sid,
                                                        Commitment.status == "confirmed")))), "matches": out}


STAGE_OF_PERSON = {"applied", "invited", "waitlist", "confirmed", "checked_in", "verified"}


@router.get("/shifts/{sid}/board")
def shift_board(sid: uuid.UUID, db=Depends(staff_db, scope="function")):
    """Staffing board for one shift (REQ-NGO-008): coordinators, people by stage, seats and next steps.

    Built only from this NGO's own records. A volunteer held up by a clash elsewhere just stays "invited"."""
    ctx, s = db
    sh = s.get(Shift, sid)  # RLS: another NGO's shift is simply not found
    if not sh:
        raise HTTPException(404, "Not found.")
    apps = s.execute(select(Application).where(Application.shift_id == sid).order_by(Application.created_at)
                     ).scalars().all()
    offers = {x.application_id: x for x in s.execute(select(Offer).where(Offer.shift_id == sid)
                                                    .order_by(Offer.created_at)).scalars()}
    commits = {c.application_id: c for c in s.execute(select(Commitment).where(Commitment.shift_id == sid)).scalars()}
    att = {a.commitment_id: a for a in s.execute(select(Attendance).where(Attendance.shift_id == sid)).scalars()}
    verified = dict(s.execute(select(ServiceRecord.attendance_id, ServiceRecord.verified_minutes).where(
        ServiceRecord.status == "verified", ServiceRecord.attendance_id.in_([a.id for a in att.values()]))).all())
    rows, people = [], []
    for a in apps:
        c, o = commits.get(a.id), offers.get(a.id)
        at = att.get(c.id) if c else None
        row = staffing.Row(application_status=a.status, offer_status=o.status if o else None,
                           commitment_status=c.status if c else None, attendance=at.status if at else None,
                           verified_minutes=int(verified.get(at.id, 0)) if at else 0, key=str(a.id))
        rows.append(row)
        st = staffing.stage(row)
        if st in STAGE_OF_PERSON:
            name = a.shared_profile.get("display_name", "Volunteer")
            if a.source == "invitation" and not c and "Marketplace" in name:
                name = "Marketplace volunteer (anonymous until they accept)"
            people.append({"key": str(a.id), "name": name, "stage": st, "source": a.source})
    coordinators = sorted((m.shared_profile or {}).get("display_name", "Coordinator") for m in s.execute(
        select(Membership).where(Membership.agency_id == sh.agency_id, Membership.status == "active",
                                 Membership.roles.any("coordinator"))).scalars())
    started = now(s) >= sh.starts_at
    available = len(broker.match(sid, include_marketplace=False)) if not started else 0
    o = s.get(Opportunity, sh.opportunity_id)
    return {"shift": {"id": str(sh.id), "title": o.title, "starts_at": iso(sh.starts_at), "ends_at": iso(sh.ends_at),
                      "started": started, "status": sh.status},
            "coordinators": coordinators, "people": people,
            **staffing.board(rows, sh.capacity, started, suggestions_available=available)}


@router.post("/applications/{aid}/offer")
def offer(aid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    o = P.make_offer(s, aid, actor(ctx))
    return {"offer_id": str(o.id)}


@router.post("/commitments/{cid}/cancel")
def cancel(cid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    P.cancel_commitment(s, cid, actor(ctx), reason="cancelled by organization")
    return {"status": "cancelled"}


class AttendanceIn(BaseModel):
    present: bool
    minutes: int | None = Field(None, ge=0, le=24 * 60)
    # set by the phone when this check-in was tapped offline and is being synced later (REQ-UIX-001)
    offline: bool = False
    recorded_at: datetime | None = None


@router.post("/commitments/{cid}/attendance")
def attendance(cid: uuid.UUID, body: AttendanceIn, db=Depends(staff_db, scope="function")):
    ctx, s = db
    if body.offline:
        try:
            existing = offline.check(s, cid, body.present, body.minutes, body.recorded_at)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        except offline.AlreadyRecorded as e:
            raise HTTPException(409, {"code": "already_recorded", "message": str(e), "status": e.status,
                                      "minutes": e.minutes}) from e
        if existing:
            return {"status": existing.status, "minutes": existing.minutes, "synced": "already_recorded"}
    a = P.verify_attendance(s, cid, body.present, actor(ctx), body.minutes)
    out = {"status": a.status, "minutes": a.minutes}
    if body.offline:
        out["synced"] = "recorded"
        out["recorded_at"] = body.recorded_at.isoformat() if body.recorded_at else None
    return out


@router.post("/shifts/{sid}/agent")
def start_agent(sid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    if not s.get(Shift, sid):
        raise HTTPException(404, "Not found.")
    s.commit()
    rid = start_run_for_shift(sid, actor=f"user:{ctx.user.id}")
    return {"run_id": str(rid) if rid else None}


# ---------------------------------------------------------------- members


@router.get("/members")
def members(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(Membership).order_by(Membership.created_at)).scalars().all()
    return [{"id": str(m.id), "name": m.shared_profile.get("display_name", "Member"), "roles": m.roles,
             "status": m.status, "skills": m.shared_profile.get("skills", []), "since": iso(m.created_at)}
            for m in rows]


class MemberDecisionIn(BaseModel):
    approve: bool


@router.post("/members/{mid}/decide")
def decide_member(mid: uuid.UUID, body: MemberDecisionIn, db=Depends(staff_db, scope="function")):
    ctx, s = db
    m = P.decide_membership(s, mid, body.approve, actor(ctx))
    return {"status": m.status}


# ---------------------------------------------------------------- agents: runs, activity, decisions


def _task_out(t: LaneTask) -> dict:
    """The shared task contract (ADR-009) plus display fields."""
    c = lifecycle.contract(t)
    return {**c, "id": str(t.id), "key": t.key, "ai_used": t.ai_used, "updated_at": iso(t.updated_at),
            "next_wake_at": iso(t.next_wake_at), "steps": list(lifecycle.LANE_STEPS.get(t.key, ()))}


@router.get("/runs")
def runs(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rs = s.execute(select(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(50)).scalars().all()
    return [{"id": str(r.id), "objective": r.objective, "status": r.status, "created_at": iso(r.created_at),
             "shift_id": str(r.shift_id) if r.shift_id else None, "steps_used": r.steps_used,
             "cost_inr": float(r.cost_inr), "summary": r.plan.get("summary")} for r in rs]


@router.get("/runs/{rid}")
def run_detail(rid: uuid.UUID, db=Depends(staff_db, scope="function")):
    ctx, s = db
    r = s.get(WorkflowRun, rid)
    if not r:
        raise HTTPException(404, "Not found.")
    tasks = s.execute(select(LaneTask).where(LaneTask.run_id == rid).order_by(LaneTask.created_at)).scalars()
    calls = s.execute(select(AiCall).where(AiCall.run_id == rid).order_by(AiCall.at)).scalars()
    acts = s.execute(select(ActivityLog).where(ActivityLog.run_id == rid).order_by(ActivityLog.at)).scalars()
    return {"id": str(r.id), "objective": r.objective, "status": r.status, "summary": r.plan.get("summary"),
            "ai_settings_version": r.ai_settings_version, "policy_version": r.policy_version,
            "config_snapshot": r.config_snapshot, "steps_used": r.steps_used, "cost_inr": float(r.cost_inr),
            "tasks": [_task_out(t) for t in tasks],
            "ai_calls": [{"lane": c.lane, "purpose": c.purpose, "provider": c.provider_id, "account": c.account_label,
                          "model": c.model, "requested_effort": c.requested_effort,
                          "applied_effort": c.applied_effort, "request": c.request, "ok": c.ok, "error": c.error,
                          "latency_ms": c.latency_ms, "tokens": [c.input_tokens, c.output_tokens, c.reasoning_tokens],
                          "cost_inr": float(c.cost_inr), "fallback_reason": c.fallback_reason, "at": iso(c.at)}
                         for c in calls],
            "activity": [{"at": iso(a.at), "lane": a.lane, "kind": a.kind, "message": a.message} for a in acts]}


class RunControlIn(BaseModel):
    action: str = Field(pattern="^(pause|resume|cancel)$")


@router.post("/runs/{rid}/control")
def run_control(rid: uuid.UUID, body: RunControlIn, db=Depends(staff_db, scope="function")):
    ctx, s = db
    r = s.get(WorkflowRun, rid)
    if not r:
        raise HTTPException(404, "Not found.")
    r.status = {"pause": "paused", "resume": "running", "cancel": "cancelled"}[body.action]
    if body.action == "cancel":
        for t in s.execute(select(LaneTask).where(LaneTask.run_id == rid)).scalars():
            if t.status not in ("completed", "failed"):
                t.status = "cancelled"
        for ob in s.execute(select(Outbox).join(LaneTask, LaneTask.id == Outbox.task_id).where(
                LaneTask.run_id == rid, Outbox.status.in_(["pending", "blocked"]))).scalars():
            ob.status = "cancelled"
    if body.action == "resume":
        for t in s.execute(select(LaneTask).where(LaneTask.run_id == rid, LaneTask.status.notin_(
                ["completed", "failed", "cancelled"]))).scalars():
            t.next_wake_at = now(s)
    return {"status": r.status}


@router.get("/activity")
def activity(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(ActivityLog).where(ActivityLog.agency_id == ctx.agency_id)
                     .order_by(ActivityLog.at.desc()).limit(100)).scalars().all()
    return [{"at": iso(a.at), "lane": a.lane, "kind": a.kind, "message": a.message,
             "run_id": str(a.run_id) if a.run_id else None} for a in rows]


@router.get("/decisions")
def decisions(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(Decision).order_by(Decision.created_at.desc()).limit(50)).scalars().all()
    return [{"id": str(d.id), "kind": d.kind, "title": d.title, "explanation": d.explanation, "tried": d.tried,
             "affected": d.affected, "options": d.options, "status": d.status, "choice": d.choice,
             "decided_by": d.decided_by, "expires_at": iso(d.expires_at), "created_at": iso(d.created_at),
             "used": d.used_at is not None} for d in rows]


class ResolveIn(BaseModel):
    choice: str


@router.post("/decisions/{did}/resolve")
def resolve(did: uuid.UUID, body: ResolveIn, db=Depends(staff_db, scope="function")):
    ctx, s = db
    d = D.resolve(s, did, body.choice, ctx.user.name)
    return {"status": d.status, "choice": d.choice}


@router.get("/outbox")
def outbox(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(Outbox).order_by(Outbox.created_at.desc()).limit(100)).scalars().all()
    return [{"id": str(o.id), "connector": o.connector_id, "action": o.action, "status": o.status,
             "attempts": o.attempts, "provider_ref": o.provider_ref, "last_error": o.last_error,
             "key": o.idempotency_key, "created_at": iso(o.created_at)} for o in rows]


# ---------------------------------------------------------------- dead-letter review (REQ-REL-002)


@router.get("/dead-letter")
def dead_letter(db=Depends(staff_db, scope="function")):
    ctx, s = db
    return deadletter.items(s)


class DiscardIn(BaseModel):
    reason: str = ""


def _dl(fn):
    try:
        return fn()
    except deadletter.DeadLetterError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/dead-letter/{kind}/{item_id}/replay")
def dead_letter_replay(kind: str, item_id: uuid.UUID, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _dl(lambda: deadletter.replay(s, kind, item_id, ctx.user.name))


@router.post("/dead-letter/{kind}/{item_id}/discard")
def dead_letter_discard(kind: str, item_id: uuid.UUID, body: DiscardIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _dl(lambda: deadletter.discard(s, kind, item_id, ctx.user.name, body.reason))


@router.get("/hours")
def hours(db=Depends(staff_db, scope="function")):
    """Verified service issued by THIS NGO only."""
    ctx, s = db
    recs = s.execute(select(ServiceRecord).where(ServiceRecord.status == "verified")).scalars().all()
    by_person: dict[uuid.UUID, int] = {}
    for r in recs:
        by_person[r.user_id] = by_person.get(r.user_id, 0) + r.verified_minutes
    names = {m.user_id: m.shared_profile.get("display_name", "Volunteer")
             for m in s.execute(select(Membership)).scalars()}
    apps = {a.user_id: a.shared_profile.get("display_name") for a in s.execute(select(Application)).scalars()}
    return {"total_minutes": sum(by_person.values()),
            "people": [{"name": names.get(u) or apps.get(u) or "Volunteer", "minutes": m}
                       for u, m in by_person.items()]}


@router.get("/hours.csv")
def hours_csv(db=Depends(staff_db, scope="function")):
    ctx, s = db
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "activity", "minutes", "status", "verified_by"])
    for r in s.execute(select(ServiceRecord).order_by(ServiceRecord.service_date)).scalars():
        # safe CSV: neutralise cells that spreadsheets would treat as formulas
        cells = [iso(r.service_date), r.title, r.verified_minutes, r.status, r.verified_by]
        w.writerow([("'" + c) if isinstance(c, str) and c[:1] in "=+-@" else c for c in cells])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=verified-hours.csv"})


# ---------------------------------------------------------------- QR check-in (REQ-PAS-004, issue #46)


class CheckinCodeIn(BaseModel):
    lat: float | None = Field(None, ge=-90, le=90)  # optional: where this phone is, for the proximity check
    lng: float | None = Field(None, ge=-180, le=180)


@router.post("/shifts/{sid}/checkin-code")
def checkin_code(sid: uuid.UUID, body: CheckinCodeIn, request: Request, db=Depends(staff_db, scope="function")):
    """A fresh, short-lived code to show at the venue. Volunteers scan it to say they've arrived."""
    ctx, s = db
    try:
        return checkin.issue_code(s, sid, f"user:{ctx.user.id}", str(request.base_url), body.lat, body.lng)
    except CheckinError as e:
        raise HTTPException(e.status, str(e)) from e


# ---------------------------------------------------------------- certificates (ADR-018, REQ-PAS-002)


@router.get("/certificates")
def certificates(db=Depends(staff_db, scope="function")):
    """Certificates THIS NGO issued (a verified service record is the certificate), newest first."""
    _, s = db
    return {"certificates": sharing.agency_records(s)}


class RevokeIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


@router.post("/certificates/{rid}/revoke")
def revoke_certificate(rid: uuid.UUID, body: RevokeIn, db=Depends(admin_db, scope="function")):
    """Only this NGO's administrators, and only this NGO's certificates: another NGO's record is not found."""
    ctx, s = db
    try:
        r = sharing.revoke_certificate(s, rid, ctx.user.name, body.reason)
    except SharingError as e:
        raise HTTPException(e.status, str(e)) from e
    return {"id": str(r.id), "status": r.status}


# ---------------------------------------------------------------- invitations by phone or email (REQ-IDN-003)


class InviteIn(BaseModel):
    channel: str = Field(pattern="^(phone|email)$")
    target: str = Field(min_length=3, max_length=200)
    roles: list[str] = ["volunteer"]


def _inv(fn):
    try:
        return fn()
    except invitations.InvitationError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/invitations")
def invitation_list(db=Depends(admin_db, scope="function")):
    ctx, s = db
    return invitations.listing(s)


@router.post("/invitations")
def invitation_create(body: InviteIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _inv(lambda: invitations.create(s, ctx.agency_id, body.channel, body.target, body.roles,
                                           ctx.user.name))


@router.post("/invitations/{inv_id}/revoke")
def invitation_revoke(inv_id: uuid.UUID, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _inv(lambda: invitations.revoke(s, inv_id, ctx.user.name))


# ---------------------------------------------------------------- Manager suggestions (ADR-021, REQ-AGT-010)


def _suggestion_out(r) -> dict:
    return {"id": str(r.id), "lane": r.lane, "kind": r.kind, "title": r.title, "change": r.change,
            "evidence": r.evidence, "status": r.status, "applied": r.applied, "decided_by": r.decided_by,
            "decided_at": iso(r.decided_at), "created_at": iso(r.created_at)}


class SuggestionDecisionIn(BaseModel):
    choice: str = Field(pattern="^(accept|edit|dismiss)$")
    change: dict | None = None


def _suggestion_call(fn):
    try:
        return fn()
    except suggestions.SuggestionError as e:
        raise HTTPException(e.status, str(e)) from e


@router.get("/suggestions")
def list_suggestions(db=Depends(staff_db, scope="function")):
    """What the Manager suggests, newest first. Suggestions the Steward refused are never listed."""
    _, s = db
    return {"suggestions": [_suggestion_out(r) for r in suggestions.visible(s)], "rates": suggestions.rates(s)}


@router.post("/suggestions/sweep")
def sweep_suggestions(db=Depends(admin_db, scope="function")):
    """Ask the Manager to look at this NGO's evidence now (it also does this after each staffing run)."""
    ctx, s = db
    made = suggestions.sweep(s, ctx.agency_id)
    return {"new": len([r for r in made if r.status == "pending"])}


@router.post("/suggestions/{sid}/decide")
def decide_suggestion(sid: uuid.UUID, body: SuggestionDecisionIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    row = _suggestion_call(lambda: suggestions.decide(s, ctx.agency_id, sid, body.choice, ctx.actor, body.change))
    return _suggestion_out(row)


@router.post("/suggestions/{sid}/rollback")
def rollback_suggestion(sid: uuid.UUID, db=Depends(admin_db, scope="function")):
    ctx, s = db
    return _suggestion_out(_suggestion_call(lambda: suggestions.rollback(s, ctx.agency_id, sid, ctx.actor)))
