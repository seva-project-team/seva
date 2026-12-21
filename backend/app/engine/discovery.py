"""The NGO discovery agent (REQ-NGO-006, ADR-025, ADR-031): find, draft, wait for a person, then send (simulated).

Run with a bypass session behind the platform-reviewer check. The steps:

  run            read the registry, rank with domain/discovery.rank, save each pick as a proposal with a draft
  edit_draft     a reviewer rewrites the message; the same output checks as agent messages apply
  approve        the only way anything leaves: a reviewer approves one proposal; the do-not-contact list and
                 the daily limit are checked again; the send is SIMULATED (kept as a mailbox copy)
  skip / never   a reviewer drops a proposal, or adds the organization to the do-not-contact list
  invite_view    what the invitation link shows the organization (public, by token)
  decline        the organization says no from the link: it goes on the do-not-contact list for good
  link_registration  the organization says yes: registration starts pre-filled from the registry entry

Every step is in the platform audit log.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..domain import discovery as D
from ..models import Agency, DoNotContact, NgoProspect, VolunteerProfile
from .skills import check_output
from .timeline import audit


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def masked(contact: str) -> str:
    local, _, domain = contact.partition("@")
    return f"{local[:1]}***@{domain}" if domain else ""


def out(s: Session, p: NgoProspect) -> dict:
    agency = s.get(Agency, p.agency_id) if p.agency_id else None
    return {"id": str(p.id), "registry_id": p.registry_id, "name": p.name, "district": p.district,
            "causes": list(p.causes or []), "agency_type": p.agency_type, "language": p.language,
            "contact": masked(p.contact), "source": p.source, "reasons": list(p.reasons or []),
            "status": p.status, "draft": p.draft, "draft_edited_by": p.draft_edited_by, "decided_by": p.decided_by,
            "decided_reason": p.decided_reason, "sent_at": p.sent_at.isoformat() if p.sent_at else None,
            "sent_message": p.sent_message, "run": p.run, "created_at": p.created_at.isoformat(),
            "registration": {"name": agency.name, "state": agency.state} if agency else None}


def _signals(s: Session) -> dict:
    """Aggregate demand and supply. Only counts per cause leave this function, never a person."""
    demand: dict[str, int] = {}
    districts: set[str] = set()
    for causes, locality in s.execute(select(VolunteerProfile.causes, VolunteerProfile.locality)):
        for c in {c.lower() for c in causes or []}:
            demand[c] = demand.get(c, 0) + 1
        if locality:
            districts.add(locality.split(",")[0].strip().lower())
    supply: dict[str, int] = {}
    on_seva: set[str] = set()
    for a in s.execute(select(Agency)).scalars():
        on_seva.add(D.normalise(a.name))
        if a.state == "active":
            for c in {c.lower() for c in a.causes or []}:
                supply[c] = supply.get(c, 0) + 1
            districts.add((a.region or "").split(",")[0].strip().lower())
    return {"demand": demand, "supply": supply, "volunteer_districts": districts, "on_seva": on_seva}


def _dnc(s: Session) -> tuple[set[str], set[str]]:
    rows = s.execute(select(DoNotContact.registry_id, DoNotContact.contact_hash)).all()
    return {r for r, _ in rows if r}, {h for _, h in rows if h}


def run(s: Session, actor: str) -> dict:
    sig = _signals(s)
    dnc_ids, dnc_hashes = _dnc(s)
    proposed = set(s.execute(select(NgoProspect.registry_id)).scalars())
    n = (s.execute(select(func.max(NgoProspect.run))).scalar() or 0) + 1
    picks, skipped = D.rank(D.load_registry(), today=now(s).astimezone(IST).date(), dnc_ids=dnc_ids,
                            dnc_hashes=dnc_hashes, proposed=proposed, **sig)
    made = []
    for pick in picks:
        e = pick["entry"]
        cause = max(e.causes, key=lambda c: sig["demand"].get(c, 0) / (1 + sig["supply"].get(c, 0)))
        p = NgoProspect(registry_id=e.registry_id, name=e.name, agency_type=e.agency_type, district=e.district,
                        causes=list(e.causes), language=e.language, contact=e.contact, source=D.REGISTRY_SOURCE,
                        score=pick["score"], reasons=pick["reasons"], status="proposed", draft=D.draft(e, cause),
                        run=n, updated_at=now(s))
        s.add(p)
        s.flush()
        made.append(p)
    audit(s, scope="platform", actor=actor, action="discovery.run", target=f"run {n}",
          details={"proposed": [p.registry_id for p in made], "skipped": len(skipped)})
    return {"run": n, "proposed": [out(s, p) for p in made], "skipped": skipped}


def overview(s: Session) -> dict:
    prospects = s.execute(select(NgoProspect).order_by(NgoProspect.run.desc(), NgoProspect.score.desc())).scalars()
    dnc = s.execute(select(DoNotContact).order_by(DoNotContact.created_at.desc())).scalars()
    return {"simulated": True, "source": D.REGISTRY_SOURCE, "daily_limit": D.DAILY_SEND_LIMIT,
            "sent_today": _sent_today(s), "prospects": [out(s, p) for p in prospects],
            "do_not_contact": [{"name": d.name, "registry_id": d.registry_id, "source": d.source, "reason": d.reason,
                                "added_by": d.added_by, "at": d.created_at.isoformat()} for d in dnc]}


def _get(s: Session, pid, statuses: tuple[str, ...] = ("proposed",)) -> NgoProspect:
    p = s.get(NgoProspect, pid)
    if p is None:
        raise D.DiscoveryError("Not found.", 404)
    if p.status not in statuses:
        raise D.DiscoveryError(f"This proposal is already {p.status}.")
    return p


def edit_draft(s: Session, pid, text: str, actor: str) -> dict:
    p = _get(s, pid)
    problems = check_output(None, text, channel="email", language=p.language)
    if problems:
        raise D.DiscoveryError(" ".join(problems), 422)
    p.draft, p.draft_edited_by, p.updated_at = text, actor, now(s)
    audit(s, scope="platform", actor=actor, action="discovery.edit_draft", target=p.registry_id)
    return out(s, p)


def _sent_today(s: Session) -> int:
    local = now(s).astimezone(IST)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return s.execute(select(func.count()).select_from(NgoProspect).where(NgoProspect.sent_at >= start)).scalar()


def _blocked(s: Session, p: NgoProspect) -> bool:
    ids, hashes = _dnc(s)
    return p.registry_id in ids or D.contact_hash(p.contact) in hashes


def approve(s: Session, pid, actor: str, base_url: str) -> dict:
    """A platform reviewer approves one first message. The send is SIMULATED: no email leaves Seva."""
    p = _get(s, pid)
    if _blocked(s, p):
        raise D.DiscoveryError("This organization is on the do-not-contact list, so nothing was sent.")
    if _sent_today(s) >= D.DAILY_SEND_LIMIT:
        raise D.DiscoveryError(f"Today's limit of {D.DAILY_SEND_LIMIT} first messages is reached. Try tomorrow.")
    problems = check_output(None, p.draft, channel="email", language=p.language)
    if problems:
        raise D.DiscoveryError(" ".join(problems), 422)
    token = secrets.token_urlsafe(24)
    link = f"{base_url.rstrip('/')}/ngo-invite/{token}"
    at = now(s)
    p.token_hash, p.token_expires_at = _hash(token), at + timedelta(days=D.INVITE_DAYS)
    p.status, p.decided_by, p.sent_at, p.updated_at = "sent", actor, at, at
    p.sent_message = D.with_link(p.draft, link)
    audit(s, scope="platform", actor=actor, action="discovery.send_simulated", target=p.registry_id,
          details={"to": masked(p.contact), "simulated": True})
    return {**out(s, p), "link": link}


def skip(s: Session, pid, actor: str, reason: str, never: bool = False) -> dict:
    p = _get(s, pid)
    p.status, p.decided_by, p.decided_reason, p.updated_at = "skipped", actor, reason, now(s)
    if never:
        s.add(DoNotContact(registry_id=p.registry_id, contact_hash=D.contact_hash(p.contact), name=p.name,
                           source="reviewer", reason=reason, added_by=actor))
    audit(s, scope="platform", actor=actor, action="discovery.never_contact" if never else "discovery.skip",
          target=p.registry_id, details={"reason": reason})
    return out(s, p)


def _by_token(s: Session, token: str) -> NgoProspect:
    if not 16 <= len(token) <= 64:
        raise D.DiscoveryError("This invitation doesn't exist.", 404)
    p = s.execute(select(NgoProspect).where(NgoProspect.token_hash == _hash(token))).scalar_one_or_none()
    if p is None:
        raise D.DiscoveryError("This invitation doesn't exist.", 404)
    return p


def _state(s: Session, p: NgoProspect) -> str:
    if p.status in ("declined", "registering"):
        return p.status
    if p.token_expires_at and now(s) >= p.token_expires_at:
        return "expired"
    return "open"


def invite_view(s: Session, token: str) -> dict:
    """What the invitation link shows: the organization's own registry details, and nothing about anyone else."""
    p = _by_token(s, token)
    state = _state(s, p)
    if state in ("declined", "expired"):
        return {"status": state}
    return {"status": state, "name": p.name, "district": p.district, "causes": list(p.causes or []),
            "agency_type": p.agency_type, "language": p.language, "message": p.draft, "source": p.source}


def decline(s: Session, token: str, reason: str = "") -> dict:
    p = _by_token(s, token)
    if _state(s, p) == "expired":
        raise D.DiscoveryError("This invitation has expired.", 410)
    if p.status != "declined":
        p.status, p.decided_by, p.decided_reason, p.updated_at = "declined", "the organization", reason, now(s)
        s.add(DoNotContact(registry_id=p.registry_id, contact_hash=D.contact_hash(p.contact), name=p.name,
                           source="declined_link", reason=reason or "Declined from the invitation link.",
                           added_by="the organization"))
        audit(s, scope="platform", actor="the organization", action="discovery.declined", target=p.registry_id)
    return {"status": "declined"}


def link_registration(s: Session, token: str, agency: Agency, actor: str) -> None:
    """The organization accepted: tie the new registration to the invitation and pre-fill what the registry
    already says (registration number). The reviewer still checks everything as for any registration."""
    p = _by_token(s, token)
    if _state(s, p) != "open":
        raise D.DiscoveryError("This invitation can no longer be used.", 410)
    p.status, p.agency_id, p.updated_at = "registering", agency.id, now(s)
    agency.wizard = {**(agency.wizard or {}), "prefill": {"registration_number": p.registry_id},
                     "invited_by_discovery": p.registry_id}
    audit(s, scope="platform", actor=actor, action="discovery.registration_started", target=p.registry_id,
          agency_id=agency.id, details={"agency": agency.name})
