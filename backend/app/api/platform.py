"""Agency registration (any signed-in person) and platform administration (reviewers).

Agency lifecycle: draft → submitted → (needs_correction ↔ submitted) → verified → active
                  active ⇄ suspended → offboarding → archived → deletion_pending
Verification here is SIMULATED and labelled so: a reviewer confirms by hand.
Platform reviewers get no default access to volunteer records.
"""

from __future__ import annotations

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..clock import now
from ..config import get_settings
from ..db import session_scope
from ..domain.discovery import DiscoveryError
from ..engine import discovery, steward, wizard
from ..models import Agency, AgencyTransition, LaneTask, Membership, Outbox
from .deps import Ctx, current, require_csrf, reviewer

router = APIRouter(prefix="/api", dependencies=[Depends(require_csrf)])

TRANSITIONS = {
    "draft": {"submitted"}, "submitted": {"verified", "needs_correction"}, "needs_correction": {"submitted"},
    "verified": {"active"}, "active": {"suspended", "offboarding"}, "suspended": {"active", "offboarding"},
    "offboarding": {"archived"}, "archived": {"deletion_pending"}, "deletion_pending": set(),
}


def transition(s, a: Agency, to: str, actor: str, reason: str, evidence: dict | None = None) -> None:
    if to not in TRANSITIONS.get(a.state, set()):
        raise HTTPException(409, f"Can't move from {a.state} to {to}.")
    a.state_version += 1
    s.add(AgencyTransition(agency_id=a.id, from_state=a.state, to_state=to, actor=actor, reason=reason,
                           evidence=evidence or {}, version=a.state_version))
    a.state = to


class RegisterIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    agency_type: str = Field("ngo", pattern="^(ngo|trust|nss_unit|foundation|community_group|custom)$")
    region: str = Field(min_length=2, max_length=120)
    language: str = "kn"
    causes: list[str] = []
    registration_number: str = ""  # e.g. NGO Darpan id (verification is simulated)
    membership_policy: str = Field("approval", pattern="^(open|approval)$")
    submit: bool = True


@router.post("/agencies/register")
def register(body: RegisterIn, ctx: Ctx = Depends(current)):
    slug = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:60] + "-" + uuid.uuid4().hex[:4]
    with session_scope(bypass_rls=True) as s:  # creating a tenant is a platform operation
        a = Agency(name=body.name, slug=slug, agency_type=body.agency_type, region=body.region,
                   language=body.language, causes=body.causes, state="draft",
                   wizard={"registration_number": body.registration_number,
                           "membership_policy": body.membership_policy, "responsible_admin": ctx.user.name})
        s.add(a)
        s.flush()
        s.add(Membership(user_id=ctx.user.id, agency_id=a.id, roles=["admin", "coordinator"], status="active",
                         shared_profile={"display_name": ctx.user.name}))
        steward.current_policy(s, a.id)  # default agent permissions, version 1
        if body.submit:
            transition(s, a, "submitted", ctx.actor, "Submitted by responsible administrator")
        return {"id": str(a.id), "state": a.state}


# ---- resumable registration wizard (REQ-NGO-001)

class WizardStep(BaseModel):
    data: dict = {}
    invite: str = ""  # an NGO discovery invitation token: registration starts pre-filled (REQ-NGO-006)


class WizardGoto(BaseModel):
    step: str


@router.post("/agencies/wizard")
def wizard_start(body: WizardStep, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:  # creating a tenant is a platform operation
        try:
            a = wizard.start(s, ctx.user, body.data)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        if body.invite:
            try:
                discovery.link_registration(s, body.invite, a, ctx.actor)
            except DiscoveryError as e:
                raise HTTPException(e.status, str(e)) from e
        return wizard.view(a)


@router.get("/agencies/wizard")
def wizard_drafts(ctx: Ctx = Depends(current)):
    """Registrations this person can still edit, newest first: the client resumes the first one."""
    with session_scope(bypass_rls=True) as s:
        return [wizard.view(a) for a in wizard.drafts(s, ctx.user.id)]


@router.put("/agencies/{aid}/wizard/{step}")
def wizard_save(aid: uuid.UUID, step: str, body: WizardStep, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        return wizard.view(wizard.save_step(s, ctx.user.id, aid, step, body.data))


@router.post("/agencies/{aid}/wizard/goto")
def wizard_goto(aid: uuid.UUID, body: WizardGoto, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        return wizard.view(wizard.goto(s, ctx.user.id, aid, body.step))


@router.post("/agencies/{aid}/wizard/test")
def wizard_test(aid: uuid.UUID, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        return wizard.view(wizard.run_test(s, ctx.user.id, aid))


@router.post("/agencies/{aid}/wizard/submit")
def wizard_submit(aid: uuid.UUID, ctx: Ctx = Depends(current)):
    with session_scope(bypass_rls=True) as s:
        a = wizard.mine(s, ctx.user.id, aid)
        gaps = wizard.missing(a.wizard or {})
        if gaps:
            raise HTTPException(409, "Finish these steps first: " + ", ".join(gaps) + ".")
        wizard.apply_policy(s, a)
        transition(s, a, "submitted", ctx.actor, "Submitted by responsible administrator",
                   {"steps": list((a.wizard or {}).get("done") or []), "test_passed": True})
        return wizard.view(a)


@router.get("/platform/agencies")
def platform_agencies(ctx: Ctx = Depends(reviewer)):
    """Aggregate counts only: no volunteer records."""
    with session_scope(bypass_rls=True) as s:
        out = []
        for a in s.execute(select(Agency).order_by(Agency.created_at)).scalars():
            members = s.execute(select(func.count()).select_from(Membership).where(
                Membership.agency_id == a.id, Membership.status == "active")).scalar()
            queued = s.execute(select(func.count()).select_from(LaneTask).where(
                LaneTask.agency_id == a.id, LaneTask.status.in_(["pending", "running", "retry_scheduled"]))).scalar()
            dead = s.execute(select(func.count()).select_from(Outbox).where(
                Outbox.agency_id == a.id, Outbox.status == "dead")).scalar()
            hist = s.execute(select(AgencyTransition).where(AgencyTransition.agency_id == a.id)
                             .order_by(AgencyTransition.at)).scalars().all()
            out.append({"id": str(a.id), "name": a.name, "type": a.agency_type, "region": a.region,
                        "state": a.state, "verification": a.verification, "is_demo": a.is_demo,
                        "registration_number": (a.wizard or {}).get("registration_number", ""),
                        "active_members": members, "queued_jobs": queued, "dead_letters": dead,
                        "allowed": sorted(TRANSITIONS.get(a.state, set())),
                        "history": [{"from": h.from_state, "to": h.to_state, "actor": h.actor, "reason": h.reason,
                                     "at": h.at.isoformat()} for h in hist]})
        return out


class TransitionIn(BaseModel):
    to: str
    reason: str = Field(min_length=3, max_length=500)


@router.post("/platform/agencies/{aid}/transition")
def platform_transition(aid: uuid.UUID, body: TransitionIn, ctx: Ctx = Depends(reviewer)):
    with session_scope(bypass_rls=True) as s:
        a = s.get(Agency, aid)
        if not a:
            raise HTTPException(404, "Not found.")
        ev = {}
        if body.to == "verified" and not get_settings().demo_enabled:
            # REQ-NGO-003: the only verification that exists today is simulated, which must never
            # activate a real production tenant.
            raise HTTPException(409, "Simulated verification is disabled in production; real verification is planned.")
        if body.to == "verified":
            a.verification = "simulated"
            ev = {"method": "SIMULATED manual review", "registration_number":
                  (a.wizard or {}).get("registration_number", ""), "note": "Never valid for a real tenant"}
        transition(s, a, body.to, f"reviewer:{ctx.user.name}", body.reason, ev)
        if body.to == "active":
            # on (re)activation, re-evaluate stale work: wake everything so lanes recheck deadlines & permissions
            for t in s.execute(select(LaneTask).where(LaneTask.agency_id == aid, LaneTask.status.notin_(
                    ["completed", "failed", "cancelled"]))).scalars():
                t.next_wake_at = now(s)
        return {"state": a.state}
