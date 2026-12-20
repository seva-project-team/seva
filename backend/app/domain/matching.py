"""Explainable volunteer matching (ADR-007, REQ-MKT-003). Pure functions: no database, no clock.

The broker gathers facts about each person and asks two questions here:

1. **Eligible?** Hard rules. A person who fails one is left out, and the reason is a code kept for tests and
   the audit, never shown to the NGO (a clash with another NGO must stay private).
2. **How good a fit?** A weighted score from factors the NGO may see ("has maths", "speaks Kannada"), each with
   its share of the score, so a coordinator can see why one person ranks above another.

The same facts and the same weights always give the same order: ties break on the opaque user id. The weights
are a versioned, data-only setting (REQ-LRN-003 lets the Learning lane propose new ones later).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

WEIGHTS_VERSION = "match-v1"
WEIGHTS: dict[str, float] = {
    "skills": 0.35,  # share of the opportunity's skills the person has
    "member": 0.20,  # already a volunteer with this NGO
    "cause": 0.15,  # the person said they care about this cause
    "language": 0.10,  # speaks a language the opportunity uses
    "nearby": 0.10,  # same locality as the opportunity's public area
    "fairness": 0.10,  # fewer recent offers first, so the same people aren't asked every time
}
MAX_OFFERS_PER_WEEK = 5  # contact-frequency limit across all agencies (REQ-MKT-004)

# Exclusion codes. Kept for tests and the audit; the NGO never sees why someone is missing.
NOT_DISCOVERABLE = "not_discoverable"
STAFF_ONLY = "staff_only"
ALREADY_INVOLVED = "already_involved"
NO_SKILL = "no_skill"
NO_LANGUAGE = "no_language"
NOT_REMOTE = "not_remote"
NOT_AVAILABLE = "not_available"
BUSY = "busy"  # another commitment overlaps: private, possibly another NGO's
CONTACT_LIMIT = "contact_limit"
BAD_DATA = "bad_data"


@dataclass(frozen=True)
class Need:
    """What the opportunity and shift ask for (all public to the NGO that owns them)."""

    skills: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    cause: str = ""
    area: str = ""
    remote: bool = False
    when: str = ""  # public label for the slot, e.g. "Sat morning"


@dataclass(frozen=True)
class Person:
    """Facts the broker gathered for one person. `free` and `in_window` are answered by the scheduling
    service, which never says why someone is busy."""

    user_id: str
    skills: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    causes: tuple[str, ...] = ()
    locality: str = ""
    remote_ok: bool = False
    member: bool = False  # active volunteer with this NGO
    staff_only: bool = False  # coordinator or admin here, not a volunteer
    discoverable: bool = False
    involved: bool = False  # already applied or invited for this shift
    in_window: bool = True  # inside the person's stated availability
    free: bool = True  # no overlapping commitment anywhere
    recent_offers: int = 0  # offers in the last 7 days, all agencies


@dataclass(frozen=True)
class Factor:
    code: str
    text: str  # plain words, safe for the NGO
    points: float  # share of the score, 0..weight
    value: str = ""  # the word(s) in the text, so the UI can say it in Kannada too


@dataclass(frozen=True)
class Match:
    user_id: str
    member: bool
    score: float  # 0..1, rounded to 3 places so the order is stable across platforms
    factors: tuple[Factor, ...] = field(default_factory=tuple)

    @property
    def reason(self) -> str:
        """One line for the roster: the factors that counted, strongest first."""
        return "; ".join(f.text for f in self.factors if f.points > 0 or f.code == "available")


def exclusion(need: Need, p: Person, include_marketplace: bool) -> str | None:
    """The first hard rule the person fails, or None if they're eligible. Order matters only for the code."""
    if p.involved:
        return ALREADY_INVOLVED
    if p.staff_only:
        return STAFF_ONLY
    if not p.member and not (include_marketplace and p.discoverable):
        return NOT_DISCOVERABLE  # private by default: non-members only if they opted in to discovery
    if need.skills and not set(need.skills) & set(p.skills):
        return NO_SKILL
    if need.languages and not set(need.languages) & set(p.languages):
        return NO_LANGUAGE
    if need.remote and not p.remote_ok:
        return NOT_REMOTE
    if not p.in_window:
        return NOT_AVAILABLE
    if not p.free:
        return BUSY
    if p.recent_offers >= MAX_OFFERS_PER_WEEK:
        return CONTACT_LIMIT
    return None


def score(need: Need, p: Person, weights: dict[str, float] | None = None) -> Match:
    """Weighted fit with the factors that produced it. Only called for eligible people."""
    w = weights or WEIGHTS
    factors: list[Factor] = []
    fit = sorted(set(need.skills) & set(p.skills))
    share = len(fit) / len(need.skills) if need.skills else 1.0
    factors.append(Factor("skills", f"has {', '.join(fit)}" if fit else "general help", w["skills"] * share,
                          ", ".join(fit)))
    factors.append(Factor("member", "volunteers with you already" if p.member
                          else "marketplace volunteer who opted in to discovery", w["member"] if p.member else 0.0))
    cares = bool(need.cause) and need.cause in p.causes
    factors.append(Factor("cause", f"cares about {need.cause}", w["cause"] if cares else 0.0, need.cause))
    langs = sorted(set(need.languages) & set(p.languages))
    factors.append(Factor("language", f"speaks {', '.join(langs)}" if langs else "language not set",
                          w["language"] if langs else 0.0, ", ".join(langs)))
    near = bool(need.area) and p.locality.strip().lower() == need.area.strip().lower()
    factors.append(Factor("nearby", f"lives in {need.area}", w["nearby"] if near and not need.remote else 0.0,
                          need.area))
    fresh = 1.0 - min(p.recent_offers, MAX_OFFERS_PER_WEEK) / MAX_OFFERS_PER_WEEK
    factors.append(Factor("fairness", "not asked recently" if p.recent_offers == 0 else "asked recently",
                          w["fairness"] * fresh))
    if need.when:
        factors.append(Factor("available", f"available {need.when}", 0.0, need.when))  # eligible people all are
    factors.sort(key=lambda f: (-f.points, f.code))
    total = round(sum(f.points for f in factors), 3)
    return Match(p.user_id, p.member, total, tuple(factors))


def rank(need: Need, people: Iterable[Person], include_marketplace: bool,
         weights: dict[str, float] | None = None) -> tuple[list[Match], dict[str, int]]:
    """Eligible people best first, plus how many were left out per reason (for tests and the audit only).

    One person's bad data never stops the ranking: they are counted under `bad_data` and skipped."""
    out: list[Match] = []
    left_out: dict[str, int] = {}
    for p in people:
        try:
            why = exclusion(need, p, include_marketplace)
            if why is None:
                out.append(score(need, p, weights))
                continue
        except (TypeError, ValueError, KeyError, AttributeError):
            why = BAD_DATA
        left_out[why] = left_out.get(why, 0) + 1
    # members first (the NGO's own people), then best score, then the opaque id so ties are reproducible
    out.sort(key=lambda m: (not m.member, -m.score, m.user_id))
    return out, left_out
