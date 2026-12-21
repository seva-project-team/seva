"""Database tables (Seva 2.0 data model).

Three kinds of data, three scopes (see docs/data-model.md):

* platform  – identities and the tenant registry (users, agencies, sessions)
* personal  – owned by one person (volunteer profile, consents, notifications,
              personal assistant work). Protected by `app.user_id`.
* agency    – owned by one NGO workspace (opportunities, shifts, rosters,
              settings, workflow runs). Protected by `app.agency_id`.

Some agency rows are *about* a person (an application, a commitment, a
service record). The person may read their own such rows (the "personal
projection") but never another agency's other rows. PostgreSQL row-level
security enforces both rules; see migrations/versions/0001_initial.py.

The volunteer's combined calendar across NGOs lives in `schedule_blocks`,
which carries no agency information and is reachable only through a few
SECURITY DEFINER functions (a "restricted scheduling service").
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def uid() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def agency_fk(nullable: bool = False) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), index=True, nullable=nullable)


def user_fk(nullable: bool = False) -> Mapped:
    return mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), index=True, nullable=nullable)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def ts(nullable: bool = True) -> Mapped:
    return mapped_column(DateTime(timezone=True), nullable=nullable)


# ======================================================================= platform


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = uid()
    # email is optional: a person may sign up with a phone number alone (REQ-IDN-004)
    email: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    phone: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)  # E.164, e.g. +919876543210
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(300))
    is_platform_reviewer: Mapped[bool] = mapped_column(Boolean, default=False)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    preferred_language: Mapped[str] = mapped_column(String(10), default="en")
    # account deletion (ADR-019): a 30-day grace period, then the purge job anonymises the row
    deletion_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    purged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # two-step sign-in (REQ-IDN-004): secrets encrypted, recovery codes hashed (engine/mfa.py)
    mfa_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_pending_secret: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    mfa_recovery: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = created()


class WebSession(Base):
    __tablename__ = "web_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    # "personal" or an agency id: the workspace this browser session is acting in
    workspace: Mapped[str] = mapped_column(String(40), default="personal")
    expires_at: Mapped[datetime] = ts(False)
    # set once the second factor is checked; None while an MFA user still owes it
    mfa_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_failures: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = created()


class OtpChallenge(Base):
    """A one-time sign-in code sent by (simulated) SMS. Only a salted hash of the code is stored."""

    __tablename__ = "otp_challenges"
    id: Mapped[uuid.UUID] = uid()
    phone: Mapped[str] = mapped_column(String(20), index=True)
    code_hash: Mapped[str] = mapped_column(String(128))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = ts(False)
    consumed_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class Agency(Base):
    __tablename__ = "agencies"
    id: Mapped[uuid.UUID] = uid()
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    agency_type: Mapped[str] = mapped_column(String(40), default="ngo")
    region: Mapped[str] = mapped_column(String(120), default="")
    language: Mapped[str] = mapped_column(String(10), default="en")
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Kolkata")
    causes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    # draft | submitted | needs_correction | verified | active | suspended | offboarding | archived | deletion_pending
    state: Mapped[str] = mapped_column(String(30), default="draft")
    state_version: Mapped[int] = mapped_column(Integer, default=1)
    verification: Mapped[str] = mapped_column(String(20), default="none")  # none | simulated | reviewed
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    wizard: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()


class AgencyTransition(Base):
    __tablename__ = "agency_transitions"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    from_state: Mapped[str] = mapped_column(String(30))
    to_state: Mapped[str] = mapped_column(String(30))
    actor: Mapped[str] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    version: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = created()


class SimClock(Base):
    """Demo clock offset shared by API and worker. Exactly one row (id=1)."""

    __tablename__ = "sim_clock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    offset_seconds: Mapped[int] = mapped_column(BigInteger, default=0)


class BrokerEvent(Base):
    """Typed, durable messages routed by the matching broker between workspaces.

    Payloads are minimal and use opaque subjects; agents never read another
    workspace's memory directly. Only the worker (bypass mode) reads this table.
    """

    __tablename__ = "broker_events"
    id: Mapped[uuid.UUID] = uid()
    type: Mapped[str] = mapped_column(String(40))  # OpportunityPublished | InvitationOffered | ...
    schema_version: Mapped[int] = mapped_column(Integer, default=1)
    actor_scope: Mapped[str] = mapped_column(String(80))  # "agency:<id>" | "personal:<user>" | "platform"
    to_scope: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(80))  # opaque reference, e.g. "shift:<id>"
    correlation_id: Mapped[str] = mapped_column(String(80))
    causation_id: Mapped[str] = mapped_column(String(80), default="")
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | delivered | rejected
    # Python-side default on purpose: a server default would need INSERT ... RETURNING, and RLS forbids
    # emitters from reading broker events back.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    delivered_at: Mapped[datetime | None] = ts()


# ======================================================================= personal


class VolunteerProfile(Base):
    """Private to its owner. NGOs only see what the person shares (Membership.shared_profile)."""

    __tablename__ = "volunteer_profiles"
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    causes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    locality: Mapped[str] = mapped_column(String(120), default="")  # optional, coarse only
    remote_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    # weekly availability windows in IST: [{"day": "sat", "from": "08:00", "to": "18:00"}]
    availability: Mapped[list] = mapped_column(JSONB, default=list)
    weekly_hour_limit: Mapped[int] = mapped_column(Integer, default=0)  # 0 = no limit
    notification_hours: Mapped[list] = mapped_column(JSONB, default=lambda: [8, 21])
    # opt-in to the marketplace broker using an opaque candidate signal. Default private.
    discoverable: Mapped[bool] = mapped_column(Boolean, default=False)
    # personal assistant: discover_only | draft_application | submit_within_rules
    # (accept_within_instructions is planned; project decision: never auto-accept in M1/M2)
    assistant_mode: Mapped[str] = mapped_column(String(40), default="discover_only")
    assistant_rules: Mapped[dict] = mapped_column(JSONB, default=dict)
    assistant_ai: Mapped[dict] = mapped_column(JSONB, default=dict)  # personal or platform model profile choice
    updated_at: Mapped[datetime] = created()


class ConsentGrant(Base):
    __tablename__ = "consent_grants"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)  # None = platform/broker
    purpose: Mapped[str] = mapped_column(String(40))  # discovery | contact | share_profile | auto_apply
    channel: Mapped[str] = mapped_column(String(20), default="in_app")  # in_app | email
    scope: Mapped[dict] = mapped_column(JSONB, default=dict)
    expires_at: Mapped[datetime | None] = ts()
    revoked_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class Notification(Base):
    """The volunteer's one inbox across every NGO."""

    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    body: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    read_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class Follow(Base):
    __tablename__ = "follows"
    __table_args__ = (UniqueConstraint("user_id", "agency_id"),)
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    created_at: Mapped[datetime] = created()


class ScheduleBlock(Base):
    """A person's busy interval [starts_at, ends_at), with no agency information.

    An exclusion constraint (added in the migration) makes overlapping blocks
    for the same person impossible, even if two NGOs confirm at the same instant.
    The app role has NO direct access; it uses sched_* functions only.
    """

    __tablename__ = "schedule_blocks"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    starts_at: Mapped[datetime] = ts(False)
    ends_at: Mapped[datetime] = ts(False)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), unique=True)
    created_at: Mapped[datetime] = created()


# ======================================================================= agency: people & work


class Membership(Base):
    """A person's relationship with one NGO. Roles are scoped to that NGO."""

    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "agency_id"),)
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    roles: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # volunteer | coordinator | admin
    # requested | invited | active | suspended | left | removed
    status: Mapped[str] = mapped_column(String(20), default="requested")
    shared_profile: Mapped[dict] = mapped_column(JSONB, default=dict)  # exactly what this NGO received
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()


class Opportunity(Base):
    __tablename__ = "opportunities"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    cause: Mapped[str] = mapped_column(String(60), default="")
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    mode: Mapped[str] = mapped_column(String(10), default="onsite")  # onsite | remote
    area: Mapped[str] = mapped_column(String(120), default="")  # public, coarse ("Shivamogga")
    venue_private: Mapped[str] = mapped_column(String(200), default="")  # shared only with confirmed people
    meeting_url_private: Mapped[str] = mapped_column(String(300), default="")
    # public | members | invite
    visibility: Mapped[str] = mapped_column(String(10), default="public")
    # manual: a coordinator offers seats | auto: the recruitment agent offers seats within policy
    offer_policy: Mapped[str] = mapped_column(String(10), default="auto")
    # draft | published | full | closed | completed | cancelled
    status: Mapped[str] = mapped_column(String(20), default="draft")
    published_at: Mapped[datetime | None] = ts()
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = created()


class Shift(Base):
    __tablename__ = "shifts"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    opportunity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("opportunities.id"), index=True)
    starts_at: Mapped[datetime] = ts(False)
    ends_at: Mapped[datetime] = ts(False)
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | full | closed | cancelled | completed
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()


ACTIVE_APPLICATION = ("submitted", "shortlisted", "offered", "accepted", "waitlisted")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        # one active registration per person per shift
        Index("uq_active_application", "shift_id", "user_id", unique=True,
              postgresql_where=text("status IN ('submitted','shortlisted','offered','accepted','waitlisted')")),
    )
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    # submitted | shortlisted | offered | accepted | declined | withdrawn | expired | waitlisted | cancelled
    status: Mapped[str] = mapped_column(String(20), default="submitted")
    source: Mapped[str] = mapped_column(String(20), default="self")  # self | invitation | assistant
    shared_profile: Mapped[dict] = mapped_column(JSONB, default=dict)  # what the NGO received for this application
    match_reason: Mapped[str] = mapped_column(Text, default="")  # never contains private constraints
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()


class Offer(Base):
    """An offer of a seat. Consumed exactly once (accepted) or it expires/withdraws."""

    __tablename__ = "offers"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    application_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("applications.id"), unique=True)
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"))
    user_id: Mapped[uuid.UUID] = user_fk()
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | consumed | declined | expired | withdrawn
    expires_at: Mapped[datetime] = ts(False)
    consumed_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class Commitment(Base):
    __tablename__ = "commitments"
    __table_args__ = (
        Index("uq_confirmed_commitment", "shift_id", "user_id", unique=True,
              postgresql_where=text("status = 'confirmed'")),
    )
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), index=True)
    user_id: Mapped[uuid.UUID] = user_fk()
    application_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("applications.id"))
    status: Mapped[str] = mapped_column(String(20), default="confirmed")  # confirmed | cancelled | completed
    created_at: Mapped[datetime] = created()


class Transition(Base):
    """Every state change of an application, offer, commitment or membership."""

    __tablename__ = "transitions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    agency_id: Mapped[uuid.UUID] = agency_fk()
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)  # the person the record is about
    entity: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    from_status: Mapped[str] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(200))  # "user:<id>", "agent:recruitment", "assistant:<user>"
    at: Mapped[datetime] = ts(False)


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("commitment_id"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"))
    user_id: Mapped[uuid.UUID] = user_fk()
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"))
    status: Mapped[str] = mapped_column(String(20), default="present")  # present | absent | disputed
    minutes: Mapped[int] = mapped_column(Integer, default=0)
    recorded_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class ServiceRecord(Base):
    """Verified service, issued by one NGO, visible to that NGO and to the volunteer."""

    __tablename__ = "service_records"
    __table_args__ = (UniqueConstraint("attendance_id", "version"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    user_id: Mapped[uuid.UUID] = user_fk()
    attendance_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("attendance.id"))
    version: Mapped[int] = mapped_column(Integer, default=1)  # corrections create a new version
    corrects_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    issuer_name: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(200))
    cause: Mapped[str] = mapped_column(String(60), default="")
    skills: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    service_date: Mapped[datetime] = ts(False)
    verified_minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="verified")  # verified | superseded | disputed | revoked
    verified_by: Mapped[str] = mapped_column(String(200))
    # Only the issuing NGO can withdraw its certificate (ADR-018, REQ-PAS-002); the reason is shown to the volunteer.
    revoked_reason: Mapped[str] = mapped_column(String(300), default="", server_default="")
    revoked_by: Mapped[str] = mapped_column(String(200), default="", server_default="")
    revoked_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


# ======================================================================= AI configuration (scoped)


class AiAccount(Base):
    """A model provider account. scope: platform (approved profile) | agency | personal.

    The gateway only ever uses accounts from the *caller's* scope (or approved
    platform profiles); it never falls back across personal/agency scopes.
    """

    __tablename__ = "ai_accounts"
    id: Mapped[uuid.UUID] = uid()
    scope: Mapped[str] = mapped_column(String(10), default="agency")
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)
    provider_id: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))
    endpoint: Mapped[str] = mapped_column(String(300), default="")
    secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    masked_identity: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(20), default="requires_setup")  # connected | unhealthy | disabled
    last_test_at: Mapped[datetime | None] = ts()
    last_test_ok_at: Mapped[datetime | None] = ts()
    last_error: Mapped[str] = mapped_column(Text, default="")
    models_cache: Mapped[list] = mapped_column(JSONB, default=list)
    models_refreshed_at: Mapped[datetime | None] = ts()
    monthly_budget_inr: Mapped[float] = mapped_column(Numeric(12, 2), default=500)
    created_at: Mapped[datetime] = created()


class AiSettingsVersion(Base):
    """Append-only agency AI settings. A run pins the version it started with."""

    __tablename__ = "ai_settings_versions"
    __table_args__ = (UniqueConstraint("agency_id", "version"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    version: Mapped[int] = mapped_column(Integer)
    default: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"account_id","model","effort"}
    lanes: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"manager": {...}, ...}
    allow_run_override: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = created()


class AiCall(Base):
    """Sanitized trace of every model call."""

    __tablename__ = "ai_calls"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lane: Mapped[str] = mapped_column(String(40))
    purpose: Mapped[str] = mapped_column(String(80))
    provider_id: Mapped[str] = mapped_column(String(60))
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    account_label: Mapped[str] = mapped_column(String(120))
    model: Mapped[str] = mapped_column(String(120))
    requested_effort: Mapped[str] = mapped_column(String(40))
    applied_effort: Mapped[str] = mapped_column(String(40))
    request: Mapped[dict] = mapped_column(JSONB, default=dict)
    response: Mapped[dict] = mapped_column(JSONB, default=dict)
    ok: Mapped[bool] = mapped_column(Boolean, default=True)
    error: Mapped[str] = mapped_column(Text, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    reasoning_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_inr: Mapped[float] = mapped_column(Numeric(12, 4), default=0)
    fallback_reason: Mapped[str] = mapped_column(Text, default="")
    at: Mapped[datetime] = created()


# ======================================================================= connectors & policy (agency)


class ConnectorAccount(Base):
    __tablename__ = "connector_accounts"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    connector_id: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    scopes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    status: Mapped[str] = mapped_column(String(20), default="connected")  # connected | needs_attention | disabled
    is_default: Mapped[bool] = mapped_column(Boolean, default=True)
    last_ok_at: Mapped[datetime | None] = ts()
    last_error: Mapped[str] = mapped_column(Text, default="")
    mcp_tools: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()


class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (UniqueConstraint("agency_id", "version"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    version: Mapped[int] = mapped_column(Integer)
    actions: Mapped[dict] = mapped_column(JSONB, default=dict)
    rules: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = created()


# ======================================================================= agentic execution


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    shift_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(30), default="staff_shift")
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | paused | completed | cancelled
    objective: Mapped[str] = mapped_column(Text, default="")
    plan: Mapped[dict] = mapped_column(JSONB, default=dict)
    ai_settings_version: Mapped[int] = mapped_column(Integer, default=0)
    policy_version: Mapped[int] = mapped_column(Integer, default=0)
    config_snapshot: Mapped[dict] = mapped_column(JSONB, default=dict)
    limits: Mapped[dict] = mapped_column(JSONB, default=dict)
    steps_used: Mapped[int] = mapped_column(Integer, default=0)
    cost_inr: Mapped[float] = mapped_column(Numeric(12, 4), default=0)
    created_at: Mapped[datetime] = created()


class LaneTask(Base):
    """A lane task and also the durable job queue row (leased by workers).

    scope = agency (NGO management agent) or personal (a volunteer's assistant).
    """

    __tablename__ = "lane_tasks"
    __table_args__ = (UniqueConstraint("dedupe_key"),)
    id: Mapped[uuid.UUID] = uid()
    scope: Mapped[str] = mapped_column(String(10), default="agency")
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("workflow_runs.id"),
                                                     index=True, nullable=True)
    key: Mapped[str] = mapped_column(String(80))
    dedupe_key: Mapped[str] = mapped_column(String(200))
    lane: Mapped[str] = mapped_column(String(40))
    objective: Mapped[str] = mapped_column(Text)
    depends_on: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    # pending | running | waiting_participant | waiting_provider | waiting_human | retry_scheduled |
    # paused | completed | failed | cancelled
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    step: Mapped[str] = mapped_column(String(30), default="observe")
    attempt: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    deadline: Mapped[datetime | None] = ts()
    next_wake_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    lease_owner: Mapped[str] = mapped_column(String(80), default="")
    lease_expires_at: Mapped[datetime | None] = ts()
    input: Mapped[dict] = mapped_column(JSONB, default=dict)
    state: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[list] = mapped_column(JSONB, default=list)
    policy_basis: Mapped[str] = mapped_column(Text, default="")
    ai_used: Mapped[dict] = mapped_column(JSONB, default=dict)
    last_error: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = created()
    created_at: Mapped[datetime] = created()


class Outbox(Base):
    __tablename__ = "outbox"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("lane_tasks.id"),
                                                      nullable=True)
    connector_id: Mapped[str] = mapped_column(String(60))
    account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(60))
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    subject_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    # pending | sending | sent | uncertain | blocked | dead | draft | cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    provider_ref: Mapped[str] = mapped_column(String(200), default="")
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = ts()
    lease_expires_at: Mapped[datetime | None] = ts()
    policy_version: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()
    sent_at: Mapped[datetime | None] = ts()


class ActionReceipt(Base):
    """Evidence that an external action happened: provider reference + how it was verified."""

    __tablename__ = "action_receipts"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    outbox_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("outbox.id"), unique=True)
    provider_ref: Mapped[str] = mapped_column(String(200))
    verified_by: Mapped[str] = mapped_column(String(80))  # response | reconciliation | read_back
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    at: Mapped[datetime] = created()


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    explanation: Mapped[str] = mapped_column(Text)
    tried: Mapped[list] = mapped_column(JSONB, default=list)
    affected: Mapped[str] = mapped_column(Text, default="")
    options: Mapped[list] = mapped_column(JSONB, default=list)
    scope: Mapped[dict] = mapped_column(JSONB, default=dict)
    scope_hash: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | resolved | expired | invalidated
    choice: Mapped[str] = mapped_column(String(40), default="")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_at: Mapped[datetime | None] = ts()
    used_at: Mapped[datetime | None] = ts()
    expires_at: Mapped[datetime] = ts(False)
    created_at: Mapped[datetime] = created()


class SkillVersion(Base):
    """An NGO's own wording for a runtime skill (ADR-029, REQ-SKL-004/005). Agency-scoped: other NGOs keep
    using the platform version. `proposed` rows (from the Manager or the Learning lane) are never used until
    an admin accepts them."""

    __tablename__ = "skill_versions"
    __table_args__ = (UniqueConstraint("agency_id", "skill_id", "version"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    skill_id: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer)
    body: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"en": "...", "kn": "..."}
    # proposed | active | superseded | rolled_back | dismissed
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    source: Mapped[str] = mapped_column(String(20), default="admin")  # admin | manager
    note: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)  # e.g. observed reply rates behind a suggestion
    created_by: Mapped[str] = mapped_column(String(200), default="")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class OutcomeSignal(Base):
    """Append-only outcome signals for evidence-based improvement (ADR-030, REQ-LRN-001). Agency-scoped:
    no NGO ever sees another's outcomes. The app role may insert and read, never update or delete."""

    __tablename__ = "outcome_signals"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    agency_id: Mapped[uuid.UUID] = agency_fk()
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lane: Mapped[str] = mapped_column(String(40), default="")
    signal: Mapped[str] = mapped_column(String(40), index=True)
    value: Mapped[float] = mapped_column(Float, default=1.0)
    skill_id: Mapped[str] = mapped_column(String(60), default="")
    skill_version: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[str] = mapped_column(String(80), default="")  # opaque, e.g. "offer:<id>"
    dedupe_key: Mapped[str] = mapped_column(String(200), unique=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    at: Mapped[datetime] = created()


class ActivityLog(Base):
    __tablename__ = "activity_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)  # personal-assistant entries
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    lane: Mapped[str] = mapped_column(String(40), default="")
    kind: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    at: Mapped[datetime] = ts(False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(10))  # personal | agency | platform
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)
    user_id: Mapped[uuid.UUID | None] = user_fk(nullable=True)
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(80))
    target: Mapped[str] = mapped_column(String(200), default="")
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    policy_version: Mapped[int] = mapped_column(Integer, default=0)
    at: Mapped[datetime] = created()


# ======================================================================= simulated external world


class SimRecord(Base):
    __tablename__ = "sim_records"
    __table_args__ = (UniqueConstraint("connector_id", "idempotency_key"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    connector_id: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(30))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    provider_ref: Mapped[str] = mapped_column(String(80))
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = created()


class SimFault(Base):
    __tablename__ = "sim_faults"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    target: Mapped[str] = mapped_column(String(60))
    fault: Mapped[str] = mapped_column(String(40))
    remaining: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()


class AgencyInvitation(Base):
    """An NGO invites a person by phone or email (REQ-IDN-003). The contact is stored only as a hash plus a masked
    hint; the invitation links to an account only when its owner has verified that same phone or email."""

    __tablename__ = "agency_invitations"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    channel: Mapped[str] = mapped_column(String(10))  # phone | email
    target_hash: Mapped[str] = mapped_column(String(64), index=True)
    target_hint: Mapped[str] = mapped_column(String(80))
    roles: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | accepted | revoked | expired
    invited_by: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = ts(False)
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    accepted_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class CheckinCode(Base):
    """A short-lived code an NGO shows at the venue so confirmed volunteers can check themselves in (REQ-PAS-004).
    Only a hash of the code is stored. A check-in is a claim of arrival, never verified hours."""

    __tablename__ = "checkin_codes"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = ts(False)
    # optional anchor for the one-time proximity check: where the coordinator's phone was when the code was made
    anchor_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    anchor_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class Checkin(Base):
    """A volunteer's own check-in at a shift. One per commitment. The volunteer's location is never stored: only
    whether they were near the code's anchor (true/false), or null when they didn't share it."""

    __tablename__ = "checkins"
    __table_args__ = (UniqueConstraint("commitment_id"),)
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    user_id: Mapped[uuid.UUID] = user_fk()
    shift_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shifts.id"), index=True)
    commitment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("commitments.id"))
    code_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("checkin_codes.id"))
    method: Mapped[str] = mapped_column(String(20), default="qr")
    near_venue: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    at: Mapped[datetime] = ts(False)


class ShareLink(Base):
    """A volunteer's expiring, revocable link to part of their passport (ADR-018, REQ-PAS-003). Only a hash of the
    link token is stored; the link shows name, organization, activity, date, hours and status, never contact details."""

    __tablename__ = "share_links"
    id: Mapped[uuid.UUID] = uid()
    user_id: Mapped[uuid.UUID] = user_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(120), default="")
    agency_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)), default=list)  # empty: every NGO
    expires_at: Mapped[datetime] = ts(False)
    revoked_at: Mapped[datetime | None] = ts()
    views: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_viewed_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class ManagerSuggestion(Base):
    """A lane change the Manager proposes (ADR-021): checked by the Steward, then accepted, edited or dismissed by
    the NGO's admin. Denied rows are kept for the audit trail and never shown."""

    __tablename__ = "manager_suggestions"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    lane: Mapped[str] = mapped_column(String(40))
    kind: Mapped[str] = mapped_column(String(30))  # skill_wording | lane_model
    title: Mapped[str] = mapped_column(String(300))
    change: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    # pending | denied | accepted | edited | dismissed | rolled_back
    status: Mapped[str] = mapped_column(String(20), default="pending")
    steward_reason: Mapped[str] = mapped_column(Text, default="")
    applied: Mapped[dict] = mapped_column(JSONB, default=dict)  # what was applied, and what it replaced
    created_by: Mapped[str] = mapped_column(String(200), default="agent:manager")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class LearningState(Base):
    """One NGO's self-learning state (ADR-030): the active, versioned configuration its agents use, the loop's own
    thresholds (only inside learning_limits.LOOP_BOUNDS), how each proposal kind has fared, and the pause switch."""

    __tablename__ = "learning_states"
    agency_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), primary_key=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    config_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    loop_settings: Mapped[dict] = mapped_column(JSONB, default=dict)
    kind_stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    cycle: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    paused: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    paused_by: Mapped[str] = mapped_column(String(200), default="", server_default="")
    paused_at: Mapped[datetime | None] = ts()
    updated_at: Mapped[datetime] = created()


class LearningProposal(Base):
    """One improvement the learning loop proposed and what became of it (REQ-LRN-002, REQ-LRN-009).
    status: rejected | unproven | lost | rolled_back | adopted | reverted | needs_owner | accepted | dismissed."""

    __tablename__ = "learning_proposals"
    id: Mapped[uuid.UUID] = uid()
    agency_id: Mapped[uuid.UUID] = agency_fk()
    cycle: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(40))
    artefact: Mapped[str] = mapped_column(String(40))
    scope: Mapped[str] = mapped_column(String(20), default="agency", server_default="agency")
    old: Mapped[dict] = mapped_column(JSONB, default=dict)
    new: Mapped[dict] = mapped_column(JSONB, default=dict)
    evidence: Mapped[dict] = mapped_column(JSONB, default=dict)
    expected: Mapped[str] = mapped_column(String(40), default="", server_default="")
    rank_score: Mapped[float] = mapped_column(Float, default=0.0, server_default="0")
    status: Mapped[str] = mapped_column(String(20))
    reason_code: Mapped[str] = mapped_column(String(40), default="", server_default="")
    reason: Mapped[str] = mapped_column(Text, default="", server_default="")
    replay: Mapped[dict] = mapped_column(JSONB, default=dict)
    slice: Mapped[dict] = mapped_column(JSONB, default=dict)
    config_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    simulated: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    created_by: Mapped[str] = mapped_column(String(200), default="agent:learning", server_default="agent:learning")
    decided_by: Mapped[str] = mapped_column(String(200), default="", server_default="")
    decided_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = ts(False)


class NgoProspect(Base):
    """An NGO the discovery agent found in a (fictional) public registry (REQ-NGO-006, ADR-025, ADR-031).
    status: proposed | sent | registering | declined | skipped. Nothing is sent until a platform reviewer approves
    the draft; the contact address is kept for that send only and never put in the message text."""

    __tablename__ = "ngo_prospects"
    id: Mapped[uuid.UUID] = uid()
    registry_id: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    agency_type: Mapped[str] = mapped_column(String(30), default="ngo")
    district: Mapped[str] = mapped_column(String(120), default="")
    causes: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    language: Mapped[str] = mapped_column(String(5), default="kn")
    contact: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(120), default="")
    score: Mapped[float] = mapped_column(Float, default=0)
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    draft: Mapped[str] = mapped_column(Text, default="")
    draft_edited_by: Mapped[str] = mapped_column(String(200), default="")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_reason: Mapped[str] = mapped_column(String(500), default="")
    token_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    token_expires_at: Mapped[datetime | None] = ts()
    sent_at: Mapped[datetime | None] = ts()
    sent_message: Mapped[str] = mapped_column(Text, default="")  # the SIMULATED mailbox copy
    agency_id: Mapped[uuid.UUID | None] = agency_fk(nullable=True)  # set when they start registering
    run: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime | None] = ts()


class DoNotContact(Base):
    """Organizations the discovery agent must never contact again (REQ-NGO-006)."""

    __tablename__ = "do_not_contact"
    id: Mapped[uuid.UUID] = uid()
    registry_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    contact_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    source: Mapped[str] = mapped_column(String(30))  # declined_link | reviewer
    reason: Mapped[str] = mapped_column(String(500), default="")
    added_by: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = created()


class AgencyConnection(Base):
    """Two NGOs that agreed to work together (REQ-NGO-009, ADR-031). status: pending | connected | declined | ended.
    A connection shares only what is already public (profile, published activities); never volunteers or records."""

    __tablename__ = "agency_connections"
    id: Mapped[uuid.UUID] = uid()
    requester_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), index=True)
    target_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    message: Mapped[str] = mapped_column(Text, default="")
    requested_by: Mapped[str] = mapped_column(String(200), default="")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


class CohostInvite(Base):
    """An invitation to co-host one published activity with a connected NGO (REQ-NGO-009).
    status: pending | accepted | declined | withdrawn | ended."""

    __tablename__ = "cohost_invites"
    id: Mapped[uuid.UUID] = uid()
    connection_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agency_connections.id"),
                                                     index=True)
    opportunity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("opportunities.id"), index=True)
    host_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), index=True)
    partner_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("agencies.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_by: Mapped[str] = mapped_column(String(200), default="")
    decided_by: Mapped[str] = mapped_column(String(200), default="")
    decided_at: Mapped[datetime | None] = ts()
    created_at: Mapped[datetime] = created()


# Which RLS policy each table gets (see migration):
AGENCY_TABLES = [  # agency_id = app.agency_id
    "agency_transitions", "connector_accounts", "policy_versions", "ai_settings_versions", "opportunities",
    "shifts", "workflow_runs", "outbox", "action_receipts", "decisions", "sim_records", "sim_faults",
]
PERSONAL_TABLES = [  # user_id = app.user_id
    "volunteer_profiles", "notifications", "follows",
]
DUAL_TABLES = [  # agency rows that the person they are about may also read (personal projection)
    "memberships", "applications", "offers", "commitments", "transitions", "attendance", "service_records",
    "consent_grants",
]
# Tables added after revision 0001 get their policies in their own migration (0001 reads the lists above):
LATER_AGENCY_TABLES = ["skill_versions", "outcome_signals", "agency_invitations",  # 0003, 0004, 0006
                       "manager_suggestions"]  # 0008
LATER_PERSONAL_TABLES = ["share_links"]  # 0009
LATER_AGENCY_TABLES += ["checkin_codes"]  # 0010
LATER_DUAL_TABLES = ["checkins"]  # 0010
LATER_AGENCY_TABLES += ["learning_states", "learning_proposals"]  # 0011
PLATFORM_ONLY_TABLES = ["ngo_prospects", "do_not_contact"]  # 0012: read and written by platform code only
TWO_AGENCY_TABLES = ["agency_connections", "cohost_invites"]  # 0013: visible to both NGOs in the row
MIXED_SCOPE_TABLES = [  # rows are either agency-scoped or personal-scoped
    "lane_tasks", "activity_log", "ai_calls", "audit_events",
]
