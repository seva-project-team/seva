"""Named, versioned metric definitions computed from the outcome store (ADR-030, REQ-LRN-011).

A metric's definition lives here in code, with a version. If a definition changes, its version goes up, so
a number in a report or a learning decision always says which definition produced it. Metrics are computed
by SQL over the caller's row-level-security scope: an NGO session sees only its own numbers.

Rates come with a Wilson 95% interval and an `enough` flag (at least stats.MIN_SAMPLE in the denominator).
Platform-wide numbers come only from `platform_rollup`, which needs at least MIN_AGENCIES agencies with
enough data each, and returns aggregates only (k-anonymity), never one agency's value.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import and_, func, literal_column, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from ..clock import IST, now
from ..models import Outbox, OutcomeSignal
from . import stats

MIN_AGENCIES = 5  # platform rollups need at least this many agencies (REQ-LRN-008)


@dataclass(frozen=True)
class Metric:
    name: str
    version: int
    title: str
    kind: str  # rate | count | amount | hours
    better: str  # higher | lower
    description: str
    guard: bool = False  # a guard metric can stop a rollout when it gets worse


METRICS: dict[str, Metric] = {m.name: m for m in (
    Metric("reply_rate", 1, "Reply rate", "rate", "higher", "Offers that got an accept or decline, of offers made."),
    Metric("acceptance_rate", 1, "Acceptance rate", "rate", "higher", "Offers accepted, of offers made."),
    Metric("attendance_rate", 1, "Attendance rate", "rate", "higher",
           "Confirmed people recorded present, of those whose attendance was recorded."),
    Metric("no_show_rate", 1, "No-show rate", "rate", "lower",
           "Confirmed people recorded absent, of those whose attendance was recorded.", guard=True),
    Metric("cancellation_rate", 1, "Cancellation rate", "rate", "lower",
           "Confirmed places later cancelled, of places accepted.", guard=True),
    Metric("suggestion_accept_rate", 1, "Suggestion accept rate", "rate", "higher",
           "Suggestions accepted or accepted with edits, of suggestions answered."),
    Metric("time_to_fill_hours", 1, "Time to fill", "hours", "lower",
           "Median hours from publishing a shift to its last place being confirmed."),
    Metric("steward_denials", 1, "Steward refusals", "count", "lower",
           "Agent actions refused by policy.", guard=True),
    Metric("duplicate_effects", 1, "Duplicate effects", "count", "lower",
           "The same action delivered more than once for the same offer. Must stay 0.", guard=True),
    Metric("hours_corrections", 1, "Hours corrections", "count", "lower",
           "Verified hours changed after first verification."),
    Metric("cost_per_filled_seat_inr", 1, "Model cost per filled place", "amount", "lower",
           "Simulated model cost divided by places accepted."),
    Metric("avg_model_latency_ms", 1, "Average model latency", "amount", "lower", "Mean model call time."),
)}


def _window(q, since: datetime | None, until: datetime | None):
    if since:
        q = q.where(OutcomeSignal.at >= since)
    if until:
        q = q.where(OutcomeSignal.at < until)
    return q


def _distinct(s: Session, signals: list[str], since, until, **filters) -> int:
    q = select(func.count(func.distinct(OutcomeSignal.subject))).where(OutcomeSignal.signal.in_(signals))
    for k, v in filters.items():
        q = q.where(getattr(OutcomeSignal, k) == v)
    return int(s.execute(_window(q, since, until)).scalar() or 0)


def _attendance(s: Session, since, until) -> tuple[int, int]:
    """(present, absent) using the latest mark per commitment: a corrected mark replaces the first one."""
    latest = _window(select(OutcomeSignal.subject, OutcomeSignal.signal)
                     .where(OutcomeSignal.signal.in_(["attended", "no_show"]))
                     .ext(distinct_on(OutcomeSignal.subject)).order_by(OutcomeSignal.subject, OutcomeSignal.id.desc()),
                     since, until).subquery()
    rows = dict(s.execute(select(latest.c.signal, func.count()).group_by(latest.c.signal)).all())
    return int(rows.get("attended", 0)), int(rows.get("no_show", 0))


def counts(s: Session, since: datetime | None = None, until: datetime | None = None, *, skill_id: str = "",
           skill_version: int = 0) -> dict[str, float]:
    """Raw counts behind the metrics. With a skill, the funnel is limited to offers that skill's messages
    were about, so two versions of a skill can be compared."""
    subjects = None
    if skill_id:
        subjects = _window(select(OutcomeSignal.subject).where(
            OutcomeSignal.signal == "message_queued", OutcomeSignal.skill_id == skill_id,
            OutcomeSignal.skill_version == skill_version), since, until).scalar_subquery()

    # Replies count only for offers made in the same window (a cohort), so a reply in the window to an offer
    # made before it can't push a rate above 100%.
    cohort = subjects if subjects is not None else _window(select(OutcomeSignal.subject).where(
        OutcomeSignal.signal == "offer_made"), since, until).scalar_subquery()

    def funnel(signals, within=None):
        q = select(func.count(func.distinct(OutcomeSignal.subject))).where(OutcomeSignal.signal.in_(signals))
        if within is not None:
            q = q.where(OutcomeSignal.subject.in_(within))
        return int(s.execute(_window(q, since, until)).scalar() or 0)

    present, absent = _attendance(s, since, until)
    answered = dict(s.execute(_window(select(OutcomeSignal.signal, func.count()).where(OutcomeSignal.signal.in_(
        ["suggestion_accepted", "suggestion_edited", "suggestion_dismissed"])).group_by(OutcomeSignal.signal),
        since, until)).all())
    sums = {sig: (total, n) for sig, total, n in s.execute(_window(
        select(OutcomeSignal.signal, func.sum(OutcomeSignal.value), func.count())
        .where(OutcomeSignal.signal.in_(["cost_inr", "latency_ms"])).group_by(OutcomeSignal.signal),
        since, until)).all()}
    fill = s.execute(_window(select(func.percentile_cont(0.5).within_group(OutcomeSignal.value), func.count())
                             .where(OutcomeSignal.signal == "shift_filled"), since, until)).one()
    offer = func.jsonb_extract_path_text(Outbox.payload, literal_column("'offer_id'")).label("offer")
    dup_q = (select(Outbox.action, offer).where(Outbox.status == "sent", offer.isnot(None))
             .group_by(Outbox.action, offer).having(func.count() > 1))
    return {
        "offers": funnel(["offer_made"]) if subjects is None else funnel(["message_queued"], subjects),
        "replied": funnel(["offer_accepted", "offer_declined"], cohort),
        "accepted": funnel(["offer_accepted"], cohort),
        "present": present, "absent": absent,
        "cancelled": _distinct(s, ["cancellation"], since, until),
        "suggestions_accepted": int(answered.get("suggestion_accepted", 0)) + int(answered.get("suggestion_edited", 0)),
        "suggestions_answered": sum(int(v) for v in answered.values()),
        "denials": _distinct(s, ["steward_denial"], since, until),
        "hours_corrections": _distinct(s, ["hours_corrected"], since, until),
        "duplicates": len(s.execute(dup_q).all()),
        "cost_inr": float(sums.get("cost_inr", (0, 0))[0] or 0),
        "latency_sum": float(sums.get("latency_ms", (0, 0))[0] or 0),
        "model_calls": int(sums.get("latency_ms", (0, 0))[1] or 0),
        "fill_median_hours": float(fill[0]) if fill[0] is not None else None,
        "shifts_filled": int(fill[1] or 0),
    }


def _rate(m: Metric, num: int, den: int) -> dict:
    low, high = stats.wilson(num, den)
    return {"metric": m.name, "version": m.version, "title": m.title, "kind": m.kind, "better": m.better,
            "guard": m.guard, "numerator": num, "denominator": den, "value": stats.rate(num, den),
            "ci": [round(low, 4), round(high, 4)], "enough": den >= stats.MIN_SAMPLE}


def _value(m: Metric, value, n: int) -> dict:
    return {"metric": m.name, "version": m.version, "title": m.title, "kind": m.kind, "better": m.better,
            "guard": m.guard, "value": value, "n": n, "enough": n > 0}


def compute(s: Session, since: datetime | None = None, until: datetime | None = None) -> list[dict]:
    c = counts(s, since, until)
    M = METRICS
    recorded = c["present"] + c["absent"]
    return [
        _rate(M["reply_rate"], c["replied"], c["offers"]),
        _rate(M["acceptance_rate"], c["accepted"], c["offers"]),
        _rate(M["attendance_rate"], c["present"], recorded),
        _rate(M["no_show_rate"], c["absent"], recorded),
        _rate(M["cancellation_rate"], min(c["cancelled"], c["accepted"]), c["accepted"]),
        _rate(M["suggestion_accept_rate"], c["suggestions_accepted"], c["suggestions_answered"]),
        _value(M["time_to_fill_hours"], c["fill_median_hours"], c["shifts_filled"]),
        _value(M["steward_denials"], c["denials"], c["denials"]),
        _value(M["duplicate_effects"], c["duplicates"], 1),
        _value(M["hours_corrections"], c["hours_corrections"], c["hours_corrections"]),
        _value(M["cost_per_filled_seat_inr"], round(c["cost_inr"] / c["accepted"], 4) if c["accepted"] else None,
               c["accepted"]),
        _value(M["avg_model_latency_ms"], round(c["latency_sum"] / c["model_calls"], 1) if c["model_calls"] else None,
               c["model_calls"]),
    ]


def funnel(s: Session, since: datetime | None = None, until: datetime | None = None) -> list[dict]:
    c = counts(s, since, until)
    return [{"step": "invited", "count": c["offers"]}, {"step": "replied", "count": c["replied"]},
            {"step": "accepted", "count": c["accepted"]}, {"step": "attended", "count": c["present"]},
            {"step": "verified", "count": c["present"]}]


def compare_skill_versions(s: Session, skill_id: str, version_a: int, version_b: int,
                           metric: str = "acceptance_rate") -> dict:
    """A/B view of two versions of one skill on a funnel rate, with the statistics verdict."""
    a = counts(s, skill_id=skill_id, skill_version=version_a)
    b = counts(s, skill_id=skill_id, skill_version=version_b)
    key = {"reply_rate": "replied", "acceptance_rate": "accepted"}[metric]
    cmp = stats.compare(a[key], a["offers"], b[key], b["offers"])
    return {"skill": skill_id, "metric": metric, "metric_version": METRICS[metric].version,
            "a": {"version": version_a, "successes": a[key], "n": a["offers"]},
            "b": {"version": version_b, "successes": b[key], "n": b["offers"]}, **cmp.as_dict()}


def daily(s: Session, days: int = 14) -> list[dict]:
    """Per-day counts in India time for the caller's agency (the daily aggregate behind Insights)."""
    start = (now(s).astimezone(IST) - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    day = func.date_trunc("day", func.timezone("Asia/Kolkata", OutcomeSignal.at)).label("day")
    rows = s.execute(select(day, OutcomeSignal.signal, func.count(func.distinct(OutcomeSignal.subject)))
                     .where(OutcomeSignal.at >= start, OutcomeSignal.signal.in_(
                         ["offer_made", "offer_accepted", "offer_declined", "attended", "no_show", "cancellation"]))
                     .group_by(day, OutcomeSignal.signal).order_by(day)).all()
    by_day: dict[str, dict] = {}
    for d, sig, n in rows:
        by_day.setdefault(d.date().isoformat(), {})[sig] = int(n)
    out = []
    for i in range(days):
        key = (start + timedelta(days=i)).date().isoformat()
        out.append({"day": key, **{k: by_day.get(key, {}).get(k, 0) for k in
                                   ("offer_made", "offer_accepted", "offer_declined", "attended", "no_show",
                                    "cancellation")}})
    return out


def k_anonymous(values: list[float], min_groups: int = MIN_AGENCIES) -> dict | None:
    """Aggregate per-agency values only when enough agencies contribute; never returns individual values."""
    if len(values) < min_groups:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    return {"agencies": len(values), "mean": round(sum(values) / len(values), 4), "median": round(median, 4)}


def platform_rollup(metric: str = "acceptance_rate", min_n: int = stats.MIN_SAMPLE) -> dict | None:
    """Platform-level view of a rate across agencies, k-anonymised. Runs with bypass (platform service only);
    each agency's rate is computed in memory and discarded, never returned or stored."""
    from ..db import session_scope

    key = {"reply_rate": "replied", "acceptance_rate": "accepted"}[metric]
    values: list[float] = []
    with session_scope(bypass_rls=True) as s:
        agencies = [r[0] for r in s.execute(select(OutcomeSignal.agency_id).distinct()).all()]
        for agency_id in agencies:
            offers = s.execute(select(func.count(func.distinct(OutcomeSignal.subject))).where(
                and_(OutcomeSignal.agency_id == agency_id, OutcomeSignal.signal == "offer_made"))).scalar() or 0
            hits = s.execute(select(func.count(func.distinct(OutcomeSignal.subject))).where(and_(
                OutcomeSignal.agency_id == agency_id,
                OutcomeSignal.signal.in_(["offer_accepted"] if key == "accepted" else
                                         ["offer_accepted", "offer_declined"])))).scalar() or 0
            if offers >= min_n:
                values.append(hits / offers)
    return k_anonymous(values)

