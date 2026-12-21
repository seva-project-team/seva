"""Resumable agency registration wizard (REQ-NGO-001).

The draft agency is created at the first step and every later step is saved to ``agency.wizard`` as it is
completed, so an administrator who closes the browser halfway resumes at the same step. Nothing is
submitted to the platform reviewer until every required step is saved and the test workflow has passed.

Steps, in order:
  identity      name, type, region, language, time zone, causes
  admin         responsible administrator, their role, verification evidence (checking it is SIMULATED)
  policies      membership policy, data retention, delegated agent actions
  integrations  optional: which simulated connectors to set up after verification
  test          a deterministic dry run of the chosen policy; no message is sent, no model is called
"""

from __future__ import annotations

import re
import uuid
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..clock import now
from ..models import Agency, Membership
from . import steward

STEPS = ("identity", "admin", "policies", "integrations", "test")
REQUIRED = ("identity", "admin", "policies", "test")
EDITABLE_STATES = ("draft", "needs_correction")

# The agent actions an administrator chooses at registration. Everything else keeps the platform default.
DELEGABLE = ("sim-mail.send_message", "sim-calendar.create_event", "seva.invite_members", "seva.invite_marketplace",
             "seva.make_offer")
INTEGRATIONS = ("sim-mail", "sim-calendar", "sim-meet", "sim-mcp-forms")


class Identity(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    agency_type: str = Field("ngo", pattern="^(ngo|trust|nss_unit|foundation|community_group|custom)$")
    region: str = Field(min_length=2, max_length=120)
    language: str = Field("kn", pattern="^(kn|en)$")
    timezone: str = "Asia/Kolkata"
    causes: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError("Unknown time zone.") from e
        return v


class Admin(BaseModel):
    responsible_admin: str = Field(min_length=2, max_length=120)
    admin_role: str = Field(min_length=2, max_length=80)
    registration_number: str = Field("", max_length=60)
    evidence_note: str = Field(min_length=5, max_length=500)  # what the reviewer can check; no uploads yet


class Policies(BaseModel):
    membership_policy: str = Field("approval", pattern="^(open|approval)$")
    data_retention_days: int = Field(365, ge=90, le=3650)
    delegated: dict[str, str] = Field(default_factory=dict)

    @field_validator("delegated")
    @classmethod
    def _modes(cls, v: dict[str, str]) -> dict[str, str]:
        for k, mode in v.items():
            if k not in DELEGABLE:
                raise ValueError(f"'{k}' can't be delegated at registration.")
            if mode not in steward.MODES:
                raise ValueError(f"Unknown mode '{mode}'.")
        return v


class Integrations(BaseModel):
    planned: list[str] = Field(default_factory=list)

    @field_validator("planned")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        bad = [c for c in v if c not in INTEGRATIONS]
        if bad:
            raise ValueError(f"Unknown connector: {', '.join(bad)}.")
        return sorted(set(v))


SCHEMAS: dict[str, type[BaseModel]] = {"identity": Identity, "admin": Admin, "policies": Policies,
                                       "integrations": Integrations}


def validate_step(step: str, data: dict) -> dict:
    """Pure validation of one step's data. Raises ValueError with a readable message."""
    if step not in SCHEMAS:
        raise ValueError(f"Unknown step '{step}'.")
    try:
        return SCHEMAS[step](**data).model_dump()
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(p) for p in first.get("loc", ()))
        raise ValueError(f"{where}: {first['msg']}" if where else first["msg"]) from e


def effective_actions(delegated: dict[str, str]) -> dict:
    """Platform defaults with the administrator's chosen modes applied (limits such as max_recipients kept)."""
    out = {k: dict(v) for k, v in steward.DEFAULT_ACTIONS.items()}
    for k, mode in delegated.items():
        out[k] = {**out.get(k, {}), "mode": mode}
    return out


MODE_TEXT = {"execute": "does it and records a receipt", "ask": "asks a coordinator first",
             "draft": "prepares a draft for a person to send", "disabled": "is not allowed"}


def dry_run(actions: dict, rules: dict) -> list[dict]:
    """The test workflow: what agents would do under this policy. Deterministic, sends nothing."""
    checks: list[dict] = []
    for key in DELEGABLE:
        mode = actions.get(key, {}).get("mode", "disabled")
        checks.append({"id": f"mode:{key}", "ok": True, "action": key, "mode": mode,
                       "text": f"{key}: the agent {MODE_TEXT[mode]}."})
    mail = actions.get("sim-mail.send_message", {})
    limit = int(mail.get("max_recipients") or 0)
    checks.append({"id": "bulk_limit", "ok": mail.get("mode") != "execute" or 0 < limit <= 60,
                   "text": f"A message to 200 people needs a coordinator (limit {limit or 'not set'})."})
    checks.append({"id": "payments", "ok": not rules.get("payments_enabled", False),
                   "text": "Payments stay disabled in the pilot."})
    checks.append({"id": "spend", "ok": float(rules.get("spend_authority_inr", 0)) == 0,
                   "text": "Agents have no spending authority."})
    q = rules.get("quiet_hours_ist")
    checks.append({"id": "quiet_hours", "ok": bool(q),
                   "text": f"Messages wait during quiet hours ({q[0]}:00–{q[1]}:00)." if q else "No quiet hours set."})
    market = actions.get("seva.invite_marketplace", {}).get("mode", "disabled")
    checks.append({"id": "marketplace_consent", "ok": market != "execute",
                   "text": "Reaching people who are not members never happens without a person's OK."})
    return checks


def missing(wizard: dict) -> list[str]:
    return [s for s in REQUIRED if s not in (wizard.get("done") or [])]


def next_step(done: list[str]) -> str:
    return next((s for s in STEPS if s not in done), "test")


# ---------------------------------------------------------------- database side (bypass-RLS session)

def mine(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID) -> Agency:
    a = s.get(Agency, agency_id)
    m = a and s.execute(select(Membership).where(
        Membership.agency_id == a.id, Membership.user_id == user_id,
        Membership.status == "active")).scalar_one_or_none()
    if not a or not m or "admin" not in (m.roles or []):
        raise HTTPException(404, "Not found.")
    if a.state not in EDITABLE_STATES:
        raise HTTPException(409, f"This registration is {a.state}; it can't be edited.")
    return a


def view(a: Agency) -> dict:
    w = dict(a.wizard or {})
    done = list(w.get("done") or [])
    return {"id": str(a.id), "name": a.name, "state": a.state, "step": w.get("step") or next_step(done),
            "done": done, "missing": missing(w), "data": {k: w.get(k) for k in SCHEMAS if w.get(k) is not None},
            "test": w.get("test"), "steps": list(STEPS), "prefill": w.get("prefill") or {}}


def _save(a: Agency, step: str, data: dict, goto: str) -> None:
    w = dict(a.wizard or {})
    done = list(w.get("done") or [])
    if step not in done:
        done.append(step)
    if step == "policies":
        w.pop("test", None)  # a changed policy must be tested again
        done = [d for d in done if d != "test"]
    w[step] = data
    w["done"] = done
    w["step"] = goto
    a.wizard = w  # reassign so SQLAlchemy sees the JSONB change


def start(s: Session, user, identity: dict) -> Agency:
    data = validate_step("identity", identity)
    slug = re.sub(r"[^a-z0-9]+", "-", data["name"].lower()).strip("-")[:60] + "-" + uuid.uuid4().hex[:4]
    a = Agency(name=data["name"], slug=slug, agency_type=data["agency_type"], region=data["region"],
               language=data["language"], timezone=data["timezone"], causes=data["causes"], state="draft", wizard={})
    s.add(a)
    s.flush()
    s.add(Membership(user_id=user.id, agency_id=a.id, roles=["admin", "coordinator"], status="active",
                     shared_profile={"display_name": user.name}))
    steward.current_policy(s, a.id)
    _save(a, "identity", data, "admin")
    return a


def drafts(s: Session, user_id: uuid.UUID) -> list[Agency]:
    return list(s.execute(
        select(Agency).join(Membership, Membership.agency_id == Agency.id)
        .where(Membership.user_id == user_id, Membership.status == "active", Membership.roles.contains(["admin"]),
               Agency.state.in_(EDITABLE_STATES))
        .order_by(Agency.created_at.desc())).scalars())


def save_step(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID, step: str, payload: dict) -> Agency:
    a = mine(s, user_id, agency_id)
    try:
        data = validate_step(step, payload)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    if step == "identity":
        for k in ("name", "agency_type", "region", "language", "timezone", "causes"):
            setattr(a, k, data[k])
    if step == "admin":
        # the reviewer screen and correction flow read these two at the top level
        w = dict(a.wizard or {})
        w["registration_number"], w["responsible_admin"] = data["registration_number"], data["responsible_admin"]
        a.wizard = w
    if step == "policies":
        w = dict(a.wizard or {})
        w["membership_policy"] = data["membership_policy"]
        a.wizard = w
    _save(a, step, data, STEPS[min(STEPS.index(step) + 1, len(STEPS) - 1)])
    return a


def goto(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID, step: str) -> Agency:
    """Move back to an earlier step (the resume point follows)."""
    a = mine(s, user_id, agency_id)
    if step not in STEPS:
        raise HTTPException(422, f"Unknown step '{step}'.")
    w = dict(a.wizard or {})
    w["step"] = step
    a.wizard = w
    return a


def run_test(s: Session, user_id: uuid.UUID, agency_id: uuid.UUID) -> Agency:
    a = mine(s, user_id, agency_id)
    w = dict(a.wizard or {})
    if "policies" not in (w.get("done") or []):
        raise HTTPException(409, "Choose policies before running the test.")
    pol = steward.current_policy(s, a.id)
    checks = dry_run(effective_actions((w.get("policies") or {}).get("delegated") or {}), pol.rules or {})
    w["test"] = {"passed": all(c["ok"] for c in checks), "checks": checks, "at": now(s).isoformat(),
                 "simulated": True}
    done = [d for d in (w.get("done") or []) if d != "test"]
    if w["test"]["passed"]:
        done.append("test")
    w["done"], w["step"] = done, "test"
    a.wizard = w
    return a


def apply_policy(s: Session, a: Agency) -> None:
    """Write the chosen delegated actions into policy version 1. Only before the agency is ever active."""
    pol = steward.current_policy(s, a.id)
    if pol.version != 1:
        return  # once the agency has edited its policy, the Steward screen owns it
    w = a.wizard or {}
    pol.actions = effective_actions((w.get("policies") or {}).get("delegated") or {})
    rules = dict(pol.rules or {})
    rules["data_retention_days"] = int((w.get("policies") or {}).get("data_retention_days", 365))
    pol.rules = rules
    pol.created_by = "registration wizard"
