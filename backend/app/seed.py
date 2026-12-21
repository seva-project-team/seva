"""Idempotent demo seed. Fictional organizations and adult volunteers only.

Run:  uv run python -m app.seed
Refuses to run when SEVA_ENV=production.

Demo identities (password for all: `seva-demo`), local use only:
  reviewer@seva.demo   platform reviewer
  lakshmi@seva.demo    admin + coordinator, Malnad Learning Trust (NGO A)
  farah@seva.demo      admin, Tunga Digital Seva Foundation (NGO B)
  ravi@seva.demo       volunteers for A, coordinates B (dual role)
  asha@seva.demo       volunteer; one account, member of A, can join B (open membership)
  nikhil@seva.demo     signed up, no NGO membership yet
  + an upcoming Sunday shift part-way through staffing (staffing board demo)
  + past verified service (Asha, Ravi, Meena, Arjun) at A, B and a third NGO, so Passport has history
  + six discoverable volunteers used by the matching agent
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta

from sqlalchemy import func, select, text

from .clock import IST, now, real_now
from .config import get_settings
from .db import session_scope
from .domain.placement import Actor, share_preview, verify_attendance
from .engine import learning, outcomes, steward
from .models import (
    Agency,
    AgencyConnection,
    AgencyTransition,
    AiAccount,
    AiSettingsVersion,
    Application,
    Attendance,
    Commitment,
    ConnectorAccount,
    ConsentGrant,
    LearningState,
    Membership,
    Offer,
    Opportunity,
    PolicyVersion,
    ServiceRecord,
    Shift,
    User,
    VolunteerProfile,
)
from .providers import registry as providers
from .providers.base import Credentials
from .security import encrypt_secret, hash_password

PASSWORD = "seva-demo"
SAT_ALL_DAY = [{"day": "sat", "from": "08:00", "to": "18:00"}, {"day": "sun", "from": "08:00", "to": "13:00"}]


def next_saturday(base: datetime) -> datetime:
    local = base.astimezone(IST)
    days = (5 - local.weekday()) % 7 or 7
    return (local + timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)


def _user(s, email, name, reviewer=False, phone=None):
    u = s.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if u:
        return u, False
    u = User(email=email, name=name, password_hash=hash_password(PASSWORD), email_verified=True,
             is_platform_reviewer=reviewer, is_demo=True, phone=phone, phone_verified=phone is not None)
    s.add(u)
    s.flush()
    return u, True


def _profile(s, u, **kw):
    p = s.get(VolunteerProfile, u.id)
    if not p:
        p = VolunteerProfile(user_id=u.id, display_name=kw.pop("display_name", u.name.split()[0]), **kw)
        s.add(p)
        s.flush()
    return p


def _agency(s, slug, name, causes, membership_policy):
    a = s.execute(select(Agency).where(Agency.slug == slug)).scalar_one_or_none()
    if a:
        return a, False
    a = Agency(name=name, slug=slug, agency_type="ngo", region="Shivamogga, Karnataka", causes=causes,
               state="active", verification="simulated", is_demo=True,
               wizard={"membership_policy": membership_policy, "completed": True})
    s.add(a)
    s.flush()
    for frm, to in [("draft", "submitted"), ("submitted", "verified"), ("verified", "active")]:
        s.add(AgencyTransition(agency_id=a.id, from_state=frm, to_state=to, actor="seed (simulated verification)",
                               reason="Demo seed: SIMULATED verification, never valid for a real tenant",
                               evidence={"simulated": True}, version=1))
    return a, True


def _member(s, u, a, roles, profile=None):
    m = s.execute(select(Membership).where(Membership.user_id == u.id, Membership.agency_id == a.id)
                  ).scalar_one_or_none()
    if not m:
        s.add(Membership(user_id=u.id, agency_id=a.id, roles=roles, status="active",
                         shared_profile=share_preview(profile) if profile else {"display_name": u.name}))


def _ai(s, a, provider_id, label, model, effort):
    acc = s.execute(select(AiAccount).where(AiAccount.agency_id == a.id, AiAccount.label == label)
                    ).scalar_one_or_none()
    if acc:
        return acc
    key = f"sim-{a.slug[:6]}-0001"
    ad = providers.adapter(provider_id)
    acc = AiAccount(scope="agency", agency_id=a.id, provider_id=provider_id, label=label,
                    secret_encrypted=encrypt_secret(key), masked_identity=ad.validate_credentials(Credentials(key)),
                    status="connected", models_cache=[m.to_dict() for m in ad.discover_models(Credentials(key))])
    s.add(acc)
    s.flush()
    s.add(AiSettingsVersion(agency_id=a.id, version=1, default={"account_id": str(acc.id), "model": model,
                                                               "effort": effort}, lanes={}, created_by="seed"))
    return acc


def _connectors(s, a, ids):
    have = {c.connector_id for c in s.execute(select(ConnectorAccount).where(ConnectorAccount.agency_id == a.id))
            .scalars()}
    scopes = {"sim-mail": ["mail.send", "mail.read"], "sim-calendar": ["calendar.read", "calendar.write"],
              "sim-meet": ["meetings.read", "meetings.write"]}
    for cid in ids:
        if cid not in have:
            s.add(ConnectorAccount(agency_id=a.id, connector_id=cid, label=f"{a.name.split()[0]} {cid[4:]} (simulated)",
                                   secret_encrypted=encrypt_secret("sim-demo-key"), scopes=scopes[cid],
                                   status="connected", config={"label": "demo"}))


def _policy(s, a, overrides=None):
    if not s.execute(select(PolicyVersion).where(PolicyVersion.agency_id == a.id)).first():
        actions = dict(steward.DEFAULT_ACTIONS)
        actions.update(overrides or {})
        s.add(PolicyVersion(agency_id=a.id, version=1, actions=actions, rules=dict(steward.DEFAULT_RULES),
                            created_by="seed"))


def _opportunity(s, a, title, **kw):
    o = s.execute(select(Opportunity).where(Opportunity.agency_id == a.id, Opportunity.title == title)
                  ).scalar_one_or_none()
    if o:
        return o, False
    shifts = kw.pop("shifts")
    o = Opportunity(agency_id=a.id, title=title, **kw)
    s.add(o)
    s.flush()
    for start, end, cap in shifts:
        s.add(Shift(agency_id=a.id, opportunity_id=o.id, starts_at=start, ends_at=end, capacity=cap))
    return o, True


def _set_clock(s, when) -> None:
    """Point the simulated clock at a past moment (None: back to real time). Demo seed only."""
    off = 0 if when is None else int((when - real_now()).total_seconds())
    s.execute(text("update sim_clock set offset_seconds = :o where id = 1"), {"o": off})


def _history(s, a, title, cause, skills, coordinator, past, people):
    """Completed past events with coordinator-verified attendance (the real verification path).

    past: list of (days_ago, start_hour, hours). people: list of (user, minutes or None for the full shift).
    """
    o = s.execute(select(Opportunity).where(Opportunity.agency_id == a.id, Opportunity.title == title)
                  ).scalar_one_or_none()
    if o:
        return
    today = now(s).astimezone(IST).replace(minute=0, second=0, microsecond=0)
    o = Opportunity(agency_id=a.id, title=title, description=f"{title} (past event, demo history).", cause=cause,
                    skills=skills, languages=["kn", "en"], mode="onsite", area="Shivamogga", visibility="public",
                    status="completed", published_at=today - timedelta(days=max(d for d, _, _ in past) + 7),
                    offer_policy="manual")
    s.add(o)
    s.flush()
    actor = Actor(f"user:{coordinator.id}", coordinator.id)
    for days_ago, hour, hours in past:
        start = (today - timedelta(days=days_ago)).replace(hour=hour)
        sh = Shift(agency_id=a.id, opportunity_id=o.id, starts_at=start, ends_at=start + timedelta(hours=hours),
                   capacity=len(people), status="completed")
        s.add(sh)
        s.flush()
        for u, minutes in people:
            app = Application(agency_id=a.id, shift_id=sh.id, user_id=u.id, status="accepted", source="self",
                              created_at=start - timedelta(days=4), updated_at=start - timedelta(days=2))
            s.add(app)
            s.flush()
            offer = Offer(agency_id=a.id, application_id=app.id, shift_id=sh.id, user_id=u.id, status="consumed",
                          expires_at=start - timedelta(days=1), consumed_at=start - timedelta(days=2),
                          created_at=start - timedelta(days=3))
            s.add(offer)
            c = Commitment(agency_id=a.id, shift_id=sh.id, user_id=u.id, application_id=app.id,
                           created_at=start - timedelta(days=2))
            s.add(c)
            s.flush()
            # signals are stamped with the (simulated) clock, so set it back to when each step happened:
            # offer and acceptance days before, attendance verified an hour after the shift
            _set_clock(s, offer.created_at)
            outcomes.record(s, agency_id=a.id, signal="offer_made", subject=f"offer:{offer.id}",
                            dedupe_key=f"seed:offer_made:{offer.id}")
            _set_clock(s, offer.consumed_at)
            outcomes.record(s, agency_id=a.id, signal="offer_accepted", subject=f"offer:{offer.id}",
                            dedupe_key=f"seed:offer_accepted:{offer.id}")
            _set_clock(s, sh.ends_at + timedelta(hours=1))
            verify_attendance(s, c.id, True, actor, minutes)
            _set_clock(s, None)


def _staffing_demo(s, a, sat, coordinator) -> None:
    """An upcoming Sunday shift part-way through staffing, so the staffing board has every stage to show:
    Meena confirmed, Ravi invited (offer open), Arjun applied and Divya on the waitlist; 4 seats."""
    title = "Sunday story reading for children"
    if s.execute(select(Opportunity).where(Opportunity.agency_id == a.id, Opportunity.title == title)).first():
        return
    start = (sat + timedelta(days=1)).replace(hour=10)
    o, _ = _opportunity(s, a, title, description="Read stories aloud with Class 4 children.",
                        cause="education", skills=["teaching"], languages=["kn"], mode="onsite", area="Shivamogga",
                        venue_private="Reading room, B H Road (fictional)", visibility="public", status="published",
                        published_at=now(s), offer_policy="manual", shifts=[(start, start + timedelta(hours=2), 4)])
    s.flush()
    sh = s.execute(select(Shift).where(Shift.opportunity_id == o.id)).scalar_one()
    who = {e: s.execute(select(User).where(User.email == e)).scalar_one()
           for e in ("meena@seva.demo", "ravi@seva.demo", "arjun@seva.demo", "divya@seva.demo")}

    def app(u, status):
        p = s.get(VolunteerProfile, u.id)
        x = Application(agency_id=a.id, shift_id=sh.id, user_id=u.id, status=status, source="self",
                        shared_profile=share_preview(p) if p else {"display_name": u.name})
        s.add(x)
        s.flush()
        return x

    meena = app(who["meena@seva.demo"], "accepted")
    s.add(Offer(agency_id=a.id, application_id=meena.id, shift_id=sh.id, user_id=meena.user_id, status="consumed",
                expires_at=start, consumed_at=now(s)))
    c = Commitment(agency_id=a.id, shift_id=sh.id, user_id=meena.user_id, application_id=meena.id)
    s.add(c)
    s.flush()
    # claim the time in the private scheduling service, as accepting an offer does; only the volunteer may
    # commit their own time, so act as Meena for this one call
    s.execute(text("select set_config('app.user_id', :u, true)"), {"u": str(meena.user_id)})
    s.execute(text("select sched_claim(:u, :a, :b, :c)"),
              {"u": meena.user_id, "a": sh.starts_at, "b": sh.ends_at, "c": c.id})
    s.execute(text("select set_config('app.user_id', '', true)"))
    ravi = app(who["ravi@seva.demo"], "offered")
    s.add(Offer(agency_id=a.id, application_id=ravi.id, shift_id=sh.id, user_id=ravi.user_id, status="open",
                expires_at=min(now(s) + timedelta(hours=48), start)))
    app(who["arjun@seva.demo"], "submitted")
    app(who["divya@seva.demo"], "waitlisted")


def run() -> None:
    if not get_settings().demo_enabled:
        print("Refusing to seed demo data when SEVA_ENV=production.")
        sys.exit(1)
    with session_scope(bypass_rls=True) as s:
        sat = next_saturday(now(s))
        reviewer, _ = _user(s, "reviewer@seva.demo", "Priya (Platform reviewer)", reviewer=True)
        lakshmi, _ = _user(s, "lakshmi@seva.demo", "Lakshmi Hegde")
        farah, _ = _user(s, "farah@seva.demo", "Farah Khan")
        ravi, _ = _user(s, "ravi@seva.demo", "Ravi Kumar")
        # fictional number: SMS is simulated, nothing is ever sent to it
        asha, _ = _user(s, "asha@seva.demo", "Asha Naik", phone="+919000000001")
        nikhil, _ = _user(s, "nikhil@seva.demo", "Nikhil Shetty")

        p_ravi = _profile(s, ravi, skills=["maths", "teaching"], languages=["kn", "en"], causes=["education"],
                          availability=SAT_ALL_DAY, discoverable=True, locality="Shivamogga")
        p_asha = _profile(s, asha, skills=["maths", "computers", "teaching"], languages=["kn", "en"],
                          causes=["education", "digital literacy"], availability=SAT_ALL_DAY, locality="Shivamogga",
                          discoverable=True, weekly_hour_limit=6)
        _profile(s, nikhil, skills=["english"], languages=["en", "kn"], availability=SAT_ALL_DAY)

        a, _ = _agency(s, "malnad-learning", "Malnad Learning Trust (fictional)", ["education"], "approval")
        b, _ = _agency(s, "tunga-digital", "Tunga Digital Seva Foundation (fictional)", ["digital literacy"],
                       "open")
        _member(s, lakshmi, a, ["admin", "coordinator"])
        _member(s, farah, b, ["admin", "coordinator"])
        _member(s, ravi, a, ["volunteer"], p_ravi)
        _member(s, ravi, b, ["coordinator"])
        _member(s, asha, a, ["volunteer"], p_asha)
        if not s.execute(select(ConsentGrant).where(ConsentGrant.user_id == asha.id)).first():
            # Asha opted in to email from NGO A only (B and others reach her in-app)
            s.add(ConsentGrant(user_id=asha.id, agency_id=a.id, purpose="contact", channel="email"))

        # matching pool: fictional discoverable adults; two are members of A, the rest are marketplace-only
        pool = [("meena@seva.demo", "Meena Gowda", ["maths", "teaching"], True),
                ("arjun@seva.demo", "Arjun Bhat", ["computers"], True),
                ("divya@seva.demo", "Divya Rao", ["maths"], False),
                ("kiran@seva.demo", "Kiran Patil", ["computers", "teaching"], False),
                ("sana@seva.demo", "Sana Sheikh", ["maths", "teaching"], False),
                ("tejas@seva.demo", "Tejas M", ["maths"], False)]
        for email, name, skills, member_a in pool:
            u, _ = _user(s, email, name)
            p = _profile(s, u, skills=skills, languages=["kn", "en"], causes=["education"],
                         availability=SAT_ALL_DAY, discoverable=True, locality="Shivamogga")
            if member_a:
                _member(s, u, a, ["volunteer"], p)

        _ai(s, a, "sim-lantern", "Lantern demo account", "lantern-1-thinking", "4096")
        _ai(s, b, "sim-banyan", "Banyan demo account", "banyan-large", "medium")
        if not s.execute(select(AiAccount).where(AiAccount.scope == "platform")).first():
            ad = providers.adapter("sim-banyan")
            s.add(AiAccount(scope="platform", provider_id="sim-banyan", label="Seva platform assistant (simulated)",
                            secret_encrypted=encrypt_secret("sim-platform-0001"), masked_identity="sim-…0001",
                            status="connected", monthly_budget_inr=1000,
                            models_cache=[m.to_dict() for m in ad.discover_models(Credentials("sim-platform-0001"))]))
        _connectors(s, a, ["sim-mail", "sim-calendar", "sim-meet"])
        _connectors(s, b, ["sim-mail", "sim-calendar"])
        _policy(s, a)
        _policy(s, b, {"sim-mail.send_message": {"mode": "execute", "max_recipients": 20}})

        def at(h, m=0):
            return sat.replace(hour=h, minute=m)

        _opportunity(s, a, "Saturday maths tutoring", description="Help Class 7 students with fractions.",
                     cause="education", skills=["maths"], languages=["kn"], mode="onsite", area="Shivamogga",
                     venue_private="Community hall, Vinoba Nagar (fictional)", visibility="public",
                     status="published", published_at=now(s), offer_policy="manual",
                     shifts=[(at(9), at(11), 3)])
        _opportunity(s, b, "Computer basics workshop", description="Teach seniors to use a smartphone and email.",
                     cause="digital literacy", skills=["computers"], languages=["kn", "en"], mode="onsite",
                     area="Shivamogga", venue_private="B library, Gopala (fictional)", visibility="public",
                     status="published", published_at=now(s), offer_policy="manual",
                     shifts=[(at(10), at(12), 4), (at(14), at(16), 4)])

        # Past verified service, so the Passport and Insights have something to show. Asha has hours at A and C,
        # Ravi at A, Meena at A and C, Arjun at A. One of Asha's records was corrected (lineage in Passport).
        c, _ = _agency(s, "sahyadri-green", "Sahyadri Green Collective (fictional)", ["environment"], "open")
        sunita, _ = _user(s, "sunita@seva.demo", "Sunita Kamath")
        _member(s, sunita, c, ["admin", "coordinator"])
        meena = s.execute(select(User).where(User.email == "meena@seva.demo")).scalar_one()
        arjun = s.execute(select(User).where(User.email == "arjun@seva.demo")).scalar_one()
        _member(s, asha, c, ["volunteer"], p_asha)
        _member(s, meena, c, ["volunteer"], s.get(VolunteerProfile, meena.id))
        # the NGO network (REQ-NGO-009): Sahyadri Green has asked to connect with Malnad; Lakshmi can answer
        if not s.execute(select(AgencyConnection).where(AgencyConnection.requester_id == c.id)).first():
            from .engine.network import default_message
            s.add(AgencyConnection(requester_id=c.id, target_id=a.id, status="pending",
                                   message=default_message(c, a), requested_by="user:Sunita Kamath"))
        # activities outside Shivamogga town, so the marketplace map shows more than one place (REQ-MKT-007)
        sun = sat + timedelta(days=8)
        _opportunity(s, c, "Riverbank tree planting", description="Plant and water saplings along the Tunga.",
                     cause="environment", skills=["gardening"], languages=["kn"], mode="onsite", area="Thirthahalli",
                     venue_private="Tunga ghat, near the bus stand (fictional)", visibility="public",
                     status="published", published_at=now(s), offer_policy="manual",
                     shifts=[(sun.replace(hour=7), sun.replace(hour=10), 12)])
        _opportunity(s, b, "Smartphone help desk", description="Help seniors with UPI, WhatsApp and video calls.",
                     cause="digital literacy", skills=["computers"], languages=["kn"], mode="onsite",
                     area="Bhadravathi", venue_private="Old town library, Bhadravathi (fictional)",
                     visibility="public", status="published", published_at=now(s), offer_policy="manual",
                     shifts=[(sun.replace(hour=15), sun.replace(hour=17), 5)])
        _history(s, a, "Exam revision: Class 10 maths", "education", ["maths", "teaching"], lakshmi,
                 [(70, 9, 2), (56, 9, 2), (42, 9, 2), (28, 9, 3)], [(asha, None), (ravi, None), (meena, None)])
        _history(s, a, "Library reading circle", "education", ["teaching"], lakshmi,
                 [(63, 15, 2), (35, 15, 2), (14, 15, 2)], [(asha, None), (arjun, 90)])
        _history(s, a, "Computer lab setup day", "digital literacy", ["computers"], lakshmi,
                 [(21, 10, 4)], [(asha, None), (arjun, None)])
        _history(s, c, "Tunga riverbank clean-up", "environment", ["outdoor"], sunita,
                 [(49, 7, 3), (7, 7, 3)], [(asha, None), (meena, None)])
        _history(s, c, "Seed ball workshop for children", "environment", ["teaching"], sunita,
                 [(30, 10, 2)], [(asha, None)])
        corrected = s.execute(select(Commitment).join(Shift, Shift.id == Commitment.shift_id)
                              .join(Opportunity, Opportunity.id == Shift.opportunity_id)
                              .where(Opportunity.title == "Library reading circle", Commitment.user_id == asha.id)
                              .order_by(Shift.starts_at.desc())).scalars().first()
        if corrected and s.execute(select(func.count()).select_from(ServiceRecord).join(
                Attendance, Attendance.id == ServiceRecord.attendance_id)
                .where(Attendance.commitment_id == corrected.id)).scalar() == 1:
            _set_clock(s, s.get(Shift, corrected.shift_id).ends_at + timedelta(days=1))
            verify_attendance(s, corrected.id, True, Actor(f"user:{lakshmi.id}", lakshmi.id), 90)
            _set_clock(s, None)
        _staffing_demo(s, a, sat, lakshmi)
        # Self-learning history on simulated volunteers (ADR-030): Malnad shows every fate a proposal can meet
        # (adopted, unproven, rejected in replay, rolled back, refused by the hard limits, waiting for the admin).
        for agency, cycles in ((a, 5), (b, 2)):
            if s.get(LearningState, agency.id) is None:
                for _ in range(cycles):
                    learning.run_cycle(s, agency.id)
        print(f"Seeded. Demo Saturday: {sat.date()} (IST). Password for demo identities: {PASSWORD}")


def reset() -> None:
    """Wipe every table (demo/test only) and reseed, so a demo always starts from the same state."""
    from sqlalchemy import create_engine, text

    from .db import reset_engine

    if not get_settings().demo_enabled:
        print("Refusing to reset when SEVA_ENV=production.")
        sys.exit(1)
    eng = create_engine(get_settings().migration_database_url)
    with eng.begin() as c:
        tables = [r[0] for r in c.execute(text(
            "select tablename from pg_tables where schemaname='public' and tablename <> 'alembic_version'"))]
        c.execute(text("TRUNCATE " + ", ".join(tables) + " CASCADE"))
        c.execute(text("INSERT INTO sim_clock (id, offset_seconds) VALUES (1, 0)"))
    eng.dispose()
    reset_engine()
    run()


if __name__ == "__main__":
    reset() if "--reset" in sys.argv else run()
