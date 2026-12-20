"""Settings → AI providers, Models & effort, Connectors, Agent permissions, Message skills, Audit, Usage.

Reading is open to staff; changing is for the NGO's administrators only.
Secrets are write-only: the API never returns them, only a masked identity.
"""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..clock import now
from ..config import get_settings
from ..connectors import registry as connectors
from ..connectors.base import ConnectorContext, ConnectorError
from ..connectors.mcp import McpClient, transport_for
from ..engine import ai_config, ai_gateway, hooks, routing, skills, steward
from ..models import (
    AiAccount,
    AiCall,
    AiSettingsVersion,
    AuditEvent,
    ConnectorAccount,
    Outbox,
    PolicyVersion,
    SkillVersion,
)
from ..providers import custom as custom_providers
from ..providers import registry as providers
from ..providers.base import Credentials, ProviderError
from ..security import decrypt_secret, encrypt_secret
from .deps import admin_db, require_csrf, staff_db

router = APIRouter(prefix="/api/agency/settings", dependencies=[Depends(require_csrf)])


def iso(dt):
    return dt.isoformat() if dt else None


def _audit(s, ctx, action, target="", details=None):
    from ..engine.timeline import audit

    audit(s, scope="agency", agency_id=ctx.agency_id, actor=ctx.user.name, action=action, target=target,
          details=details or {})


# ---------------------------------------------------------------- AI providers


@router.get("/ai/providers")
def provider_catalogue(db=Depends(staff_db, scope="function")):
    ctx, s = db
    accounts = s.execute(select(AiAccount).where(AiAccount.agency_id == ctx.agency_id, AiAccount.scope == "agency")
                         ).scalars().all()
    out = []
    for entry, implemented in providers.catalogue():
        mine = [a for a in accounts if a.provider_id == entry.id]
        if not implemented:
            state = "planned"
        elif any(a.status == "connected" for a in mine):
            state = "connected"
        elif any(a.status == "unhealthy" for a in mine):
            state = "unhealthy"
        elif mine and all(a.status == "disabled" for a in mine):
            state = "disabled"
        else:
            state = "requires_setup" if implemented else "planned"
        if not implemented and mine:
            state = "requires_setup"  # e.g. a saved custom provider waiting for the reviewed adapter
        ad = providers.adapter(entry.id)
        out.append({"id": entry.id, "name": entry.name, "description": entry.description, "auth": entry.auth,
                    "simulated": entry.simulated, "implemented": implemented, "state": state,
                    "auth_doc": ad.auth_doc if ad else "", "accounts": len(mine),
                    "endpoint": entry.endpoint, "region": entry.region, "capabilities": list(entry.capabilities),
                    "kannada": entry.kannada, "origin": entry.origin, "docs_url": entry.docs_url,
                    "needs_outside_setup": entry.requires_setup})
    return out


class CustomProviderIn(BaseModel):
    name: str = Field(max_length=60)
    base_url: str = Field(max_length=300)
    auth_header: str = Field(max_length=41)
    secret: str = Field(min_length=1, max_length=500)  # write-only
    models: list[str] = Field(max_length=custom_providers.MAX_MODELS)
    capabilities: list[str] = Field(max_length=len(custom_providers.CAPABILITIES))
    monthly_budget_inr: float = Field(500, ge=0, le=1_000_000)


@router.post("/ai/custom-providers")
def add_custom_provider(body: CustomProviderIn, db=Depends(admin_db, scope="function")):
    """Save an admin's description of an OpenAI-compatible provider after the address safety checks.

    Nothing is sent to the address: the account is stored as Requires setup, and the AI gateway refuses
    accounts that aren't Connected, so no model call can reach it until a reviewed adapter exists.
    """
    ctx, s = db
    try:
        spec = custom_providers.check_spec(body.name, body.base_url, body.auth_header, body.models,
                                           body.capabilities, get_settings().ai_allowlist,
                                           custom_providers.system_resolver)
    except custom_providers.EndpointRefused as e:
        raise HTTPException(400, str(e)) from e
    models = [{"id": m, "display_name": m, "declared_capabilities": list(spec.capabilities), "verified": False}
              for m in spec.models]
    a = AiAccount(scope="agency", agency_id=ctx.agency_id, provider_id="custom", label=spec.name,
                  endpoint=spec.base_url, secret_encrypted=encrypt_secret(body.secret),
                  masked_identity=f"{spec.auth_header}: …{body.secret[-4:]}" if len(body.secret) >= 8
                  else f"{spec.auth_header}: ••••",
                  status="requires_setup", models_cache=models, monthly_budget_inr=body.monthly_budget_inr,
                  last_error="Planned: Seva doesn't call custom providers until the compatible adapter "
                             "passes platform review.")
    s.add(a)
    s.flush()
    _audit(s, ctx, "ai_account.add_custom", a.label, {"host": spec.base_url.split("/")[2],
                                                       "models": list(spec.models)})
    return _account_out(s, a)


def _account_out(s, a: AiAccount) -> dict:
    spend = ai_gateway.month_spend(s, a.id)
    return {"id": str(a.id), "provider_id": a.provider_id, "label": a.label, "endpoint": a.endpoint,
            "masked_identity": a.masked_identity, "status": a.status, "last_test_at": iso(a.last_test_at),
            "last_test_ok_at": iso(a.last_test_ok_at), "last_error": a.last_error,
            "monthly_budget_inr": float(a.monthly_budget_inr), "month_spend_inr": spend,
            "models_refreshed_at": iso(a.models_refreshed_at), "models": a.models_cache}


@router.get("/ai/accounts")
def ai_accounts(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(AiAccount).where(AiAccount.agency_id == ctx.agency_id, AiAccount.scope == "agency")
                     .order_by(AiAccount.created_at)).scalars().all()
    settings = ai_config.latest_settings(s, ctx.agency_id)
    used = set()
    if settings:
        used = {settings.default.get("account_id")} | {v.get("account_id") for v in settings.lanes.values()}
    return [{**_account_out(s, a), "in_use": str(a.id) in used} for a in rows]


class AccountIn(BaseModel):
    provider_id: str
    label: str = Field(min_length=1, max_length=120)
    endpoint: str = ""
    secret: str = Field(min_length=1, max_length=500)  # write-only
    monthly_budget_inr: float = Field(500, ge=0, le=1_000_000)


def _test(a: AiAccount) -> None:
    ad = providers.adapter(a.provider_id)
    a.last_test_at = now_utc()
    if ad is None:
        # e.g. a saved custom provider: never contacted until a reviewed adapter is installed
        a.status = "requires_setup"
        a.last_error = "Planned: no reviewed adapter for this provider yet, so Seva did not contact it."
        return
    try:
        creds = Credentials(decrypt_secret(a.secret_encrypted), a.endpoint)
        a.masked_identity = ad.validate_credentials(creds)
        a.models_cache = [m.to_dict() for m in ad.discover_models(creds)]
        a.models_refreshed_at = a.last_test_at
        a.status, a.last_error, a.last_test_ok_at = "connected", "", a.last_test_at
    except ProviderError as e:
        a.status, a.last_error = ("unhealthy" if e.kind != "auth" else "requires_setup"), f"{e.kind}: {e}"


def now_utc():
    from ..clock import real_now

    return real_now()


@router.post("/ai/accounts")
def add_account(body: AccountIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    if not providers.adapter(body.provider_id):
        raise HTTPException(400, "That provider is listed but not implemented yet (Planned).")
    a = AiAccount(scope="agency", agency_id=ctx.agency_id, provider_id=body.provider_id, label=body.label,
                  endpoint=body.endpoint, secret_encrypted=encrypt_secret(body.secret),
                  monthly_budget_inr=body.monthly_budget_inr)
    s.add(a)
    s.flush()
    _test(a)
    _audit(s, ctx, "ai_account.add", a.label, {"provider": a.provider_id, "status": a.status})
    return _account_out(s, a)


class AccountPatch(BaseModel):
    action: str = Field(pattern="^(test|rotate|disable|enable|refresh)$")
    secret: str | None = None


@router.post("/ai/accounts/{aid}")
def account_action(aid: uuid.UUID, body: AccountPatch, db=Depends(admin_db, scope="function")):
    ctx, s = db
    a = s.execute(select(AiAccount).where(AiAccount.id == aid, AiAccount.agency_id == ctx.agency_id,
                                          AiAccount.scope == "agency")).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Not found.")
    if body.action == "rotate":
        if not body.secret:
            raise HTTPException(400, "Enter the new key.")
        a.secret_encrypted = encrypt_secret(body.secret)
        _test(a)
    elif body.action in ("test", "refresh"):
        _test(a)
    elif body.action == "disable":
        a.status = "disabled"  # takes effect before the next model call, even in running runs
    elif body.action == "enable":
        _test(a)
    _audit(s, ctx, f"ai_account.{body.action}", a.label, {"status": a.status})
    return _account_out(s, a)


@router.delete("/ai/accounts/{aid}")
def delete_account(aid: uuid.UUID, db=Depends(admin_db, scope="function")):
    ctx, s = db
    a = s.execute(select(AiAccount).where(AiAccount.id == aid, AiAccount.agency_id == ctx.agency_id,
                                          AiAccount.scope == "agency")).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Not found.")
    settings = ai_config.latest_settings(s, ctx.agency_id)
    if settings and str(a.id) in ({settings.default.get("account_id")} |
                                  {v.get("account_id") for v in settings.lanes.values()}):
        raise HTTPException(409, "This account is used by your model settings. Choose another first.")
    s.delete(a)
    _audit(s, ctx, "ai_account.delete", a.label)
    return {"ok": True}


# ---------------------------------------------------------------- models & effort


@router.get("/ai/settings")
def get_ai_settings(db=Depends(staff_db, scope="function")):
    ctx, s = db
    st = ai_config.latest_settings(s, ctx.agency_id)
    eff = {lane: ai_config.resolve(s, ctx.agency_id, st, lane).to_dict() for lane in ai_config.AI_LANES}
    return {"version": st.version if st else 0, "default": st.default if st else {},
            "lanes": st.lanes if st else {}, "fallback": st.fallback if st else {},
            "allow_run_override": st.allow_run_override if st else False, "effective": eff,
            "lane_names": ai_config.AI_LANES,
            "platform_default": "Built-in deterministic templates (no model)"}


class Choice(BaseModel):
    account_id: str | None = None
    model: str | None = None
    effort: str = "provider_default"
    max_output_tokens: int = Field(800, ge=16, le=32000)
    timeout_s: int = Field(30, ge=1, le=300)


class AiSettingsIn(BaseModel):
    default: Choice
    lanes: dict[str, Choice] = {}
    fallback: Choice | None = None
    allow_run_override: bool = False


@router.put("/ai/settings")
def put_ai_settings(body: AiSettingsIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    problems = {}
    for name, ch in [("default", body.default), *[(k, v) for k, v in body.lanes.items()],
                     *([("fallback", body.fallback)] if body.fallback else [])]:
        if name not in ("default", "fallback") and name not in ai_config.AI_LANES:
            problems[name] = "Unknown lane."
            continue
        ok, why, _, _ = ai_config.check_choice(s, ctx.agency_id, ch.model_dump())
        if not ok:
            problems[name] = why
    if problems:
        raise HTTPException(422, {"message": "Some choices are not valid.", "problems": problems})
    v = ai_config.next_version(s, ctx.agency_id)
    s.add(AiSettingsVersion(agency_id=ctx.agency_id, version=v, default=body.default.model_dump(),
                            lanes={k: c.model_dump() for k, c in body.lanes.items() if c.account_id},
                            fallback=body.fallback.model_dump() if body.fallback else {},
                            allow_run_override=body.allow_run_override, created_by=ctx.user.name))
    _audit(s, ctx, "ai_settings.save", f"v{v}")
    return {"version": v, "note": "New runs use this version; running runs keep the version they started with."}


class TestIn(BaseModel):
    lane: str = "manager"
    prompt: str = Field("Say hello to a new volunteer in one sentence.", max_length=2000)


@router.post("/ai/test")
def test_console(body: TestIn, db=Depends(staff_db, scope="function")):
    """Synthetic prompt through the real gateway with the lane's effective config."""
    ctx, s = db
    st = ai_config.latest_settings(s, ctx.agency_id)
    eff = ai_config.resolve(s, ctx.agency_id, st, body.lane).to_dict()
    t0 = time.perf_counter()
    text_, trace = ai_gateway.generate(
        s, agency_id=ctx.agency_id, run=None, task=None, lane=body.lane, purpose="test_console",
        messages=[{"role": "user", "content": body.prompt}], vars={"prompt": body.prompt},
        fallback_text="(deterministic path: no model configured for this lane)", config=eff)
    call = None
    if trace.get("ai_call_id"):
        call = s.get(AiCall, uuid.UUID(trace["ai_call_id"]))
    return {"effective": eff, "response": text_[:600], "trace": trace,
            "wire_request": call.request if call else None,
            "usage": [call.input_tokens, call.output_tokens, call.reasoning_tokens] if call else None,
            "latency_ms": call.latency_ms if call else int((time.perf_counter() - t0) * 1000)}


@router.get("/usage")
def usage(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(AiCall.lane, AiCall.model, func.count(), func.sum(AiCall.cost_inr),
                            func.sum(AiCall.input_tokens + AiCall.output_tokens + AiCall.reasoning_tokens))
                     .where(AiCall.agency_id == ctx.agency_id).group_by(AiCall.lane, AiCall.model)).all()
    return [{"lane": r[0], "model": r[1], "calls": r[2], "cost_inr": float(r[3] or 0), "tokens": int(r[4] or 0)}
            for r in rows]


# ---------------------------------------------------------------- connectors


@router.get("/connectors")
def connector_catalogue(db=Depends(staff_db, scope="function")):
    ctx, s = db
    accs = s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == ctx.agency_id)).scalars().all()
    out = []
    for m in connectors.manifests().values():
        mine = [a for a in accs if a.connector_id == m["id"]]
        if not m.get("implemented"):
            state = "planned"
        elif any(a.status == "needs_attention" for a in mine):
            state = "needs_attention"
        elif any(a.status == "connected" for a in mine):
            state = "connected"
        else:
            state = "available"
        out.append({"manifest": m, "state": state, "routes": _route_options(m["category"]),
                    "accounts": [_connector_out(a, m, accs) for a in mine]})
    return out


def _route_options(category: str) -> list[dict]:
    return [{"route": r, "purpose": p} for r, p in routing.ROUTES.get(category, [])]


def _candidates(accs, category: str) -> list[routing.Candidate]:
    out = []
    ordered = sorted(accs, key=lambda a: (not a.is_default, a.created_at))
    for i, a in enumerate(ordered):
        m = connectors.manifest(a.connector_id)
        if m and m["category"] == category and m.get("implemented"):
            out.append(routing.Candidate(a.id, a.status, a.is_default, list((a.config or {}).get("routes", [])), i))
    return out


def _connector_out(a: ConnectorAccount, m: dict, accs) -> dict:
    """Owner, capabilities, grant expiry and disconnect effects next to each account (REQ-CON-002)."""
    caps = [{"id": x["id"], "name": x["name"]} for x in m.get("actions", [])
            if set(x.get("scopes", [])) <= set(a.scopes or [])]
    effect = routing.disconnect_effect(_candidates(accs, m["category"]), a.id, m["category"]) \
        if a.status != "disabled" else {"account": str(a.id), "routes": [], "stops": []}
    labels = {str(x.id): x.label for x in accs}
    for r in effect["routes"]:
        r["falls_back_to_label"] = labels.get(r["falls_back_to"] or "", "")
    cfg = a.config or {}
    return {"id": str(a.id), "label": a.label, "status": a.status, "scopes": a.scopes,
            "last_ok_at": iso(a.last_ok_at), "last_error": a.last_error, "is_default": a.is_default,
            "mcp_tools": a.mcp_tools, "config": {k: v for k, v in cfg.items() if k not in ("routes", "added_by")},
            "owner": cfg.get("added_by", ""), "capabilities": caps, "routes": list(cfg.get("routes", [])),
            "grant_expires_at": cfg.get("grant_expires_at"), "disconnect_effect": effect}


class ConnectorIn(BaseModel):
    connector_id: str
    config: dict = {}
    secret: str = Field(min_length=1, max_length=500)
    scopes: list[str] = []


@router.post("/connectors")
def add_connector(body: ConnectorIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    m = connectors.manifest(body.connector_id)
    if not m or not m.get("implemented"):
        raise HTTPException(400, "This connector is planned, not implemented yet.")
    allowed = {sc for a in m["actions"] for sc in a["scopes"]}
    if set(body.scopes) - allowed:
        raise HTTPException(400, f"Unknown scopes: {sorted(set(body.scopes) - allowed)}")
    for f in m["config_schema"]["fields"]:
        if f.get("required") and not body.config.get(f["key"]):
            raise HTTPException(400, f"'{f['label']}' is required.")
    if m.get("mcp"):
        try:
            transport_for(body.config.get("endpoint", ""))
        except ConnectorError as e:
            raise HTTPException(400, str(e)) from e
    same_kind = [x for x in s.execute(select(ConnectorAccount).where(
        ConnectorAccount.agency_id == ctx.agency_id)).scalars()
        if (connectors.manifest(x.connector_id) or {}).get("category") == m["category"] and x.status != "disabled"]
    a = ConnectorAccount(agency_id=ctx.agency_id, connector_id=m["id"], label=body.config.get("label", m["name"]),
                         config={**{k: v for k, v in body.config.items() if k not in ("secret", "routes", "added_by")},
                                 "added_by": ctx.user.name},
                         secret_encrypted=encrypt_secret(body.secret), scopes=body.scopes or sorted(allowed),
                         status="connected", is_default=not any(x.is_default for x in same_kind))
    s.add(a)
    s.flush()
    _audit(s, ctx, "connector.add", a.label, {"connector": m["id"], "scopes": a.scopes})
    return {"id": str(a.id)}


class ConnectorAction(BaseModel):
    action: str = Field(pattern="^(test|disable|reconnect|rotate|make_default|discover|select_tools|route)$")
    secret: str | None = None
    tools: list[str] = []
    routes: list[str] = []


@router.post("/connectors/{cid}")
def connector_action(cid: uuid.UUID, body: ConnectorAction, db=Depends(admin_db, scope="function")):
    ctx, s = db
    a = s.execute(select(ConnectorAccount).where(ConnectorAccount.id == cid,
                                                 ConnectorAccount.agency_id == ctx.agency_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(404, "Not found.")
    m = connectors.manifest(a.connector_id)
    result: dict = {}
    if body.action == "test":
        ad = connectors.adapter(a.connector_id)
        if m.get("mcp"):
            try:
                result["tools"] = McpClient(transport_for(a.config.get("endpoint", ""))).discover()
                a.last_ok_at, a.last_error = now(s), ""
            except ConnectorError as e:
                a.last_error = str(e)
        elif ad:
            ok, msg = ad.health(ConnectorContext(ctx.agency_id, a.id, a.label, a.scopes,
                                                 decrypt_secret(a.secret_encrypted), a.config))
            secret_ok = decrypt_secret(a.secret_encrypted).startswith("sim-")
            result = {"ok": ok and secret_ok, "message": msg if secret_ok else "Credential rejected"}
            if ok and secret_ok:
                a.last_ok_at, a.last_error = now(s), ""
    elif body.action == "disable":
        a.status = "disabled"
    elif body.action in ("reconnect", "rotate"):
        if body.secret:
            a.secret_encrypted = encrypt_secret(body.secret)
        a.status, a.last_error = "connected", ""
        # resume only actions that were blocked because the account was disconnected
        for ob in s.execute(select(Outbox).where(Outbox.account_id == a.id, Outbox.status == "blocked")).scalars():
            ob.status, ob.next_attempt_at = "pending", None
    elif body.action == "make_default":
        for other in s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == ctx.agency_id)).scalars():
            if connectors.manifest(other.connector_id)["category"] == m["category"]:
                other.is_default = other.id == a.id
    elif body.action == "route":
        bad = set(body.routes) - routing.valid_routes(m["category"])
        if bad:
            raise HTTPException(400, f"These can't be routed to a {m['category']} account: {sorted(bad)}")
        if a.status == "disabled" and body.routes:
            raise HTTPException(409, "Reconnect this account before routing work to it.")
        for other in s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == ctx.agency_id,
                                                              ConnectorAccount.id != a.id)).scalars():
            if connectors.manifest(other.connector_id)["category"] == m["category"]:
                kept = [r for r in (other.config or {}).get("routes", []) if r not in body.routes]
                other.config = {**(other.config or {}), "routes": kept}  # one account per route
        a.config = {**(a.config or {}), "routes": sorted(set(body.routes))}
        result["routes"] = a.config["routes"]
    elif body.action == "discover" and m.get("mcp"):
        result["tools"] = McpClient(transport_for(a.config.get("endpoint", ""))).discover()
    elif body.action == "select_tools" and m.get("mcp"):
        current = {t["name"]: t for t in McpClient(transport_for(a.config.get("endpoint", ""))).discover()}
        a.mcp_tools = {n: {"selected": n in body.tools, "schema_hash": current[n]["schema_hash"]}
                       for n in current}
    _audit(s, ctx, f"connector.{body.action}", a.label, {"routes": body.routes} if body.action == "route" else None)
    return {"status": a.status, **result}


# ---------------------------------------------------------------- agent permissions


@router.get("/policy")
def get_policy(db=Depends(staff_db, scope="function")):
    ctx, s = db
    p = steward.current_policy(s, ctx.agency_id)
    summary = []
    for key, rule in sorted(p.actions.items()):
        mode = rule.get("mode")
        plain = {"execute": "Agents may do this within the rules", "ask": "Agents must ask a person each time",
                 "draft": "Agents may prepare this but not send it", "disabled": "Agents may not do this"}[mode]
        summary.append({"action": key, "mode": mode, "plain": plain,
                        "limits": {k: v for k, v in rule.items() if k != "mode"}})
    return {"version": p.version, "actions": summary, "rules": p.rules,
            "hard_rules": ["Payments are disabled in the pilot", "No contact without consent",
                           "Suspended organizations cannot act", "A model can never override a denial"]}


class PolicyIn(BaseModel):
    actions: dict[str, dict]
    rules: dict = {}


@router.put("/policy")
def put_policy(body: PolicyIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    cur = steward.current_policy(s, ctx.agency_id)
    for k, v in body.actions.items():
        if v.get("mode") not in steward.MODES:
            raise HTTPException(400, f"Invalid mode for {k}.")
    rules = {**cur.rules, **body.rules}
    rules["payments_enabled"] = False  # hard rule in the pilot
    p = PolicyVersion(agency_id=ctx.agency_id, version=cur.version + 1, actions={**cur.actions, **body.actions},
                      rules=rules, created_by=ctx.user.name)
    s.add(p)
    _audit(s, ctx, "policy.save", f"v{p.version}", {"changed": list(body.actions)}, )
    return {"version": p.version}


# ---------------------------------------------------------------- message skills and hooks (ADR-029)


def _version_row(v: SkillVersion) -> dict:
    return {"id": str(v.id), "skill": v.skill_id, "version": v.version, "status": v.status, "source": v.source,
            "body": v.body, "note": v.note, "evidence": v.evidence, "created_by": v.created_by,
            "decided_by": v.decided_by, "created_at": iso(v.created_at), "decided_at": iso(v.decided_at)}


@router.get("/skills")
def list_skills(db=Depends(staff_db, scope="function")):
    """Each skill as this NGO uses it (its own wording if accepted), with any suggestions waiting."""
    ctx, s = db
    waiting = dict(s.execute(select(SkillVersion.skill_id, func.count()).where(SkillVersion.status == "proposed")
                             .group_by(SkillVersion.skill_id)).all())
    return [{**skills.effective(s, ctx.agency_id, sid).summary(), "platform_version": sk.version,
             "suggestions": int(waiting.get(sid, 0))} for sid, sk in skills.SKILLS.items()]


class PreviewIn(BaseModel):
    audience: str
    language: str
    channel: str
    body: dict | None = None  # try unsaved wording


@router.post("/skills/{skill_id}/preview")
def preview_skill(skill_id: str, body: PreviewIn, db=Depends(staff_db, scope="function")):
    """The model-free template with fictional sample facts, and the result of the output check."""
    import dataclasses

    ctx, s = db
    try:
        sk = skills.effective(s, ctx.agency_id, skill_id)
        if body.body:
            sk = dataclasses.replace(sk, body={**sk.body, **body.body})
        text = skills.render(sk, body.audience, body.language, body.channel, sk.sample)
    except (skills.SkillError, KeyError) as e:
        raise HTTPException(400, str(e)) from e
    text = skills.fill(text, {"name": "Priya", "role": "volunteer"})
    problems = skills.check_output(sk, text, channel=body.channel, language=body.language, facts=sk.sample)
    return {"skill": sk.id, "version": sk.version, "origin": sk.origin, "text": text, "length": len(text),
            "limit": skills.CHANNEL_LIMITS[body.channel],
            "bilingual": skills.needs_bilingual(body.language, body.channel), "problems": problems}


@router.get("/skills/{skill_id}/versions")
def skill_versions(skill_id: str, db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(SkillVersion).where(SkillVersion.skill_id == skill_id)
                     .order_by(SkillVersion.version.desc())).scalars().all()
    return [_version_row(v) for v in rows]


class WordingIn(BaseModel):
    body: dict[str, str]
    note: str = ""


def _skill_call(fn):
    try:
        return fn()
    except skills.SkillError as e:
        raise HTTPException(400, str(e)) from e


@router.post("/skills/{skill_id}/versions")
def save_skill_version(skill_id: str, body: WordingIn, db=Depends(admin_db, scope="function")):
    """An admin saves the NGO's own wording. It must pass every output check in every variant (REQ-SKL-004)."""
    ctx, s = db
    v = _skill_call(lambda: skills.save_version(s, ctx.agency_id, skill_id, body.body, ctx.user.name,
                                                note=body.note))
    _audit(s, ctx, "skill.save", f"{skill_id} v{v.version}", {"note": body.note})
    return _version_row(v)


@router.post("/skills/{skill_id}/rollback")
def rollback_skill(skill_id: str, db=Depends(admin_db, scope="function")):
    ctx, s = db
    sk = _skill_call(lambda: skills.rollback(s, ctx.agency_id, skill_id, ctx.user.name))
    _audit(s, ctx, "skill.rollback", skill_id, {"now_using": f"{sk.origin} v{sk.version}"})
    return sk.summary()


class SuggestionIn(BaseModel):
    body: dict[str, str]
    note: str
    evidence: dict = Field(default_factory=dict)


@router.post("/skills/{skill_id}/suggestions")
def suggest_skill_change(skill_id: str, body: SuggestionIn, db=Depends(staff_db, scope="function")):
    """The Manager's way to propose a skill change (ADR-021). Staff can trigger it in the demo; the change waits
    for an admin, and lanes keep the current version meanwhile (REQ-SKL-005)."""
    ctx, s = db
    v = _skill_call(lambda: skills.suggest(s, ctx.agency_id, skill_id, body.body, by="agent:manager",
                                           note=body.note, evidence=body.evidence))
    _audit(s, ctx, "skill.suggest", f"{skill_id} v{v.version}", {"note": body.note, "evidence": body.evidence})
    return _version_row(v)


class DecideIn(BaseModel):
    choice: str  # accept | edit | dismiss
    body: dict[str, str] | None = None


@router.post("/skills/versions/{vid}/decide")
def decide_skill_suggestion(vid: uuid.UUID, body: DecideIn, db=Depends(admin_db, scope="function")):
    ctx, s = db
    v = _skill_call(lambda: skills.decide(s, ctx.agency_id, vid, body.choice, ctx.user.name, body.body))
    _audit(s, ctx, f"skill.{body.choice}", f"{v.skill_id} v{v.version}")
    return _version_row(v)


@router.get("/hooks")
def list_hooks(db=Depends(staff_db, scope="function")):
    return hooks.registry()


@router.get("/audit")
def audit_log(db=Depends(staff_db, scope="function")):
    ctx, s = db
    rows = s.execute(select(AuditEvent).where(AuditEvent.agency_id == ctx.agency_id)
                     .order_by(AuditEvent.at.desc()).limit(200)).scalars().all()
    return [{"at": iso(r.at), "actor": r.actor, "action": r.action, "target": r.target, "details": r.details}
            for r in rows]
