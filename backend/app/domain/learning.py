"""The self-learning loop's pure parts (ADR-030, REQ-LRN-002 to REQ-LRN-007). No database, no models, no clock.

Seva has no real volunteers yet, so the loop learns against a **deterministic outcome simulator**: a seeded
population of fictional volunteers whose replies, confirmations and no-shows depend on what Seva does (when the
reminder goes out, which language comes first, how early it is sent, how much matching weighs reliability).
The same agency and cycle always produce the same numbers, so every test and every demo run is repeatable.
Everything the simulator produces is labelled simulated; it never touches the outcome store or real people.

Pieces, in loop order:

* `population` / `activity_by_hour` / `simulate`  the simulated world and what can be observed of it.
* `KINDS` and `candidate`   the proposal types and how each one turns evidence into one typed proposal.
* `replay`                  old vs new on held-out simulated runs, plus the safety checks (quiet hours etc.).
* `slice_trial`             a staged A/B on a small slice of the next window, with the no-show guard.
* `rank_kinds`              the recursive step: rank proposal types by how earlier ones fared.
* `tune_settings`           the loop adjusts its own thresholds, only inside learning_limits.LOOP_BOUNDS.
"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass

from ..engine import stats

# The values Seva's agents use for one NGO. Every key belongs to an allowlisted, data-only artefact.
DEFAULT_CONFIG: dict = {"reminder_hour": 10, "reminder_lead_hours": 24, "language_first": "en",
                        "reliability_weight": 0.2, "offer_expiry_hours": 48}  # 48 h = placement.DEFAULT_OFFER_HOURS
DEFAULT_LOOP: dict = {"min_sample": 30, "alpha": 0.05, "prob_threshold": 0.95, "slice_fraction": 0.10,
                      "guard_max_rise": 0.03}

REPLAY_N = 1500  # simulated offers per version in replay
WINDOW_N = 1500  # simulated offers in the next live window; the slice gets slice_fraction of them
PER_CYCLE = 2  # proposals tried per cycle
ACCEPT_GIVEN_REPLY = 0.75
MIN_HOUR_SHARE = 0.05  # an hour must be the peak for at least this share of volunteers to be proposed


@dataclass(frozen=True)
class Kind:
    key: str  # the config key it changes ("" for kinds that try to change something outside the config)
    artefact: str  # learning_limits artefact type
    target: str  # reply_rate | attendance_rate
    order: int  # tie-break when ranking


KINDS: dict[str, Kind] = {
    "reminder_hour": Kind("reminder_hour", "reminder_timing", "reply_rate", 0),
    "language_first": Kind("language_first", "skill_wording", "reply_rate", 1),
    "reminder_lead": Kind("reminder_lead_hours", "reminder_timing", "reply_rate", 2),
    "reliability_weight": Kind("reliability_weight", "matching_weights", "attendance_rate", 3),
    "offer_expiry": Kind("offer_expiry_hours", "default_setting", "reply_rate", 4),
    # A naive idea the loop is never allowed to act on: reach more people by widening the audience.
    "audience_widen": Kind("", "audience", "reply_rate", 5),
}


def seed_of(*parts) -> int:
    return int(hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:12], 16)


# ---------------------------------------------------------------- the simulated world


@dataclass(frozen=True)
class SimVolunteer:
    language: str  # kn | en
    peak_hour: float  # when they are most likely to read and answer a message (IST)
    reliability: float  # 0..1


@dataclass(frozen=True)
class Population:
    volunteers: tuple[SimVolunteer, ...]
    kannada_share: float
    peak_mean: float


def population(agency_key: str, n: int = 300) -> Population:
    """A fictional volunteer population, fixed for an agency. Different NGOs get different habits."""
    rng = random.Random(seed_of(agency_key, "population"))
    kannada_share = round(0.55 + 0.30 * rng.random(), 3)
    peak_mean = round(18.0 + 2.5 * rng.random(), 2)
    vols = tuple(SimVolunteer("kn" if rng.random() < kannada_share else "en",
                              min(22.5, max(7.0, rng.gauss(peak_mean, 1.6))), rng.betavariate(6, 2))
                 for _ in range(n))
    return Population(vols, kannada_share, peak_mean)


def activity_by_hour(pop: Population) -> dict[int, float]:
    """Observable evidence: the share of volunteers most active in each hour (IST)."""
    counts: dict[int, int] = {}
    for v in pop.volunteers:
        h = int(round(v.peak_hour)) % 24
        counts[h] = counts.get(h, 0) + 1
    return {h: round(c / len(pop.volunteers), 3) for h, c in sorted(counts.items())}


def in_quiet_hours(hour: int, quiet: list[int] | None) -> bool:
    if not quiet:
        return False
    start, end = int(quiet[0]), int(quiet[1])
    return hour >= start or hour < end if start > end else start <= hour < end


def p_reply(cfg: dict, v: SimVolunteer) -> float:
    fit = math.exp(-((cfg["reminder_hour"] - v.peak_hour) ** 2) / (2 * 2.5 ** 2))
    p = 0.28 + 0.30 * fit
    p += 0.12 if cfg["language_first"] == v.language else 0.0
    p += 0.07 if cfg["reminder_lead_hours"] <= 6 else 0.0  # short notice feels urgent...
    p += 0.06 if cfg["offer_expiry_hours"] <= 24 else 0.0
    return min(0.95, p)


def p_no_show(cfg: dict, v: SimVolunteer) -> float:
    p = 0.04 + 0.10 * (1 - v.reliability)
    p += 0.20 if cfg["reminder_lead_hours"] <= 6 else 0.0  # ...but people who say yes at short notice miss more
    w = min(0.5, max(0.0, cfg["reliability_weight"]))
    return max(0.01, p * (1 - 1.2 * (w - 0.2)))


@dataclass
class Counts:
    offers: int = 0
    replies: int = 0
    accepted: int = 0
    no_shows: int = 0
    attended: int = 0
    quiet_violations: int = 0

    def successes(self, target: str) -> tuple[int, int]:
        return (self.replies, self.offers) if target == "reply_rate" else (self.attended, self.accepted)

    def as_dict(self) -> dict:
        return dict(self.__dict__)


def simulate(cfgs: list[dict], pop: Population, seed: int, n: int, quiet: list[int] | None = None,
             arm_of=None) -> list[Counts]:
    """Run `n` simulated offers. Every arm sees the same volunteers and the same random draws (common random
    numbers), so differences come from the configuration, not luck. `arm_of(i)` picks the arm for offer i
    (default: every arm sees every offer, which is what replay does)."""
    rng = random.Random(seed)
    out = [Counts() for _ in cfgs]
    for i in range(n):
        v = pop.volunteers[rng.randrange(len(pop.volunteers))]
        u_reply, u_accept, u_show = rng.random(), rng.random(), rng.random()
        arms = range(len(cfgs)) if arm_of is None else [arm_of(i)]
        for a in arms:
            cfg, c = cfgs[a], out[a]
            c.offers += 1
            if in_quiet_hours(int(cfg["reminder_hour"]), quiet):
                c.quiet_violations += 1
            if u_reply < p_reply(cfg, v):
                c.replies += 1
                if u_accept < ACCEPT_GIVEN_REPLY:
                    c.accepted += 1
                    if u_show < p_no_show(cfg, v):
                        c.no_shows += 1
                    else:
                        c.attended += 1
    return out


# ---------------------------------------------------------------- proposing


def candidate(kind: str, cfg: dict, pop: Population, tried: list[dict]) -> dict | None:
    """One typed proposal for `kind`, or None when there is nothing new worth trying. `tried` holds this NGO's
    earlier proposals of the same kind ({"new": ..., "status": ...}); a value that already failed is not
    proposed again, but an unproven one may be retried."""
    failed = {repr(t["new"]) for t in tried if t["status"] in ("rejected", "lost", "rolled_back", "dismissed",
                                                                  "reverted")}
    open_ = {repr(t["new"]) for t in tried if t["status"] in ("needs_owner", "accepted")}
    k = KINDS[kind]

    def fresh(new: dict) -> bool:
        return repr(new) not in failed and repr(new) not in open_ and any(cfg.get(x) != y for x, y in new.items()
                                                                         if x in cfg)

    if kind == "reminder_hour":
        act = activity_by_hour(pop)
        for hour, share in sorted(act.items(), key=lambda kv: (-kv[1], kv[0])):
            if share < MIN_HOUR_SHARE:
                break
            new = {"reminder_hour": hour}
            if fresh(new):
                return {"new": new, "evidence": {"activity_by_hour": act, "peak_share": share},
                        "expected": "more replies"}
        return None
    if kind == "language_first":
        lang = "kn" if pop.kannada_share >= 0.5 else "en"
        new = {"language_first": lang}
        return {"new": new, "evidence": {"kannada_share": pop.kannada_share}, "expected": "more replies"} \
            if fresh(new) else None
    if kind == "reminder_lead":
        new = {"reminder_lead_hours": 2}
        return {"new": new, "evidence": {"note": "short_notice_replies"}, "expected": "faster replies"} \
            if fresh(new) else None
    if kind == "reliability_weight":
        new = {"reliability_weight": 0.35}
        return {"new": new, "evidence": {"note": "no_shows_cluster"}, "expected": "fewer no-shows"} \
            if fresh(new) else None
    if kind == "offer_expiry":
        new = {"offer_expiry_hours": 24}
        return {"new": new, "evidence": {"note": "late_replies"}, "expected": "faster replies"} \
            if fresh(new) else None
    if kind == "audience_widen":
        new = {"audience": "marketplace"}
        return {"new": new, "evidence": {"note": "more_people"}, "expected": "more replies"} \
            if repr(new) not in failed else None
    raise ValueError(f"unknown kind {k}")


# ---------------------------------------------------------------- replay and the slice


def replay(kind: str, old_cfg: dict, new_cfg: dict, pop: Population, seed: int, loop: dict,
           quiet: list[int] | None) -> dict:
    """Old vs new on held-out simulated runs. Passes only if the new version is better on its target metric
    and breaks no safety check. Guard metrics (no-shows) are not judged here: replay predicts replies, but only
    real attendance shows whether people turn up, which is why the slice exists."""
    a, b = simulate([old_cfg, new_cfg], pop, seed, REPLAY_N, quiet)
    target = KINDS[kind].target
    cmp = stats.compare(*a.successes(target), *b.successes(target), min_n=int(loop["min_sample"]),
                        alpha=float(loop["alpha"]), prob_threshold=float(loop["prob_threshold"]))
    checks = {"quiet_hours": b.quiet_violations, "duplicates": 0, "unauthorized": 0}
    if b.quiet_violations:
        code = "quiet_hours"
    elif cmp.verdict != "b_better":
        code = "not_better"
    else:
        code = "passed"
    return {"code": code, "target": target, "a": a.as_dict(), "b": b.as_dict(), "comparison": cmp.as_dict(),
            "checks": checks}


def slice_trial(kind: str, old_cfg: dict, new_cfg: dict, pop: Population, seed: int, loop: dict) -> dict:
    """A/B on the next window: `slice_fraction` of offers get the new version. Rolls back when the no-show guard
    is breached; adopts only when the slice wins with enough people; otherwise the proposal stays unproven or is
    lost."""
    frac = float(loop["slice_fraction"])
    cut = max(1, round(WINDOW_N * frac))
    rng = random.Random(seed_of(seed, "assign"))
    order = list(range(WINDOW_N))
    rng.shuffle(order)
    in_b = set(order[:cut])
    a, b = simulate([old_cfg, new_cfg], pop, seed, WINDOW_N, arm_of=lambda i: 1 if i in in_b else 0)
    target = KINDS[kind].target
    min_n = int(loop["min_sample"])
    breached, guard_reason = stats.guard_breached(a.no_shows, a.accepted, b.no_shows, b.accepted,
                                                  float(loop["guard_max_rise"]), min_n=min_n)
    cmp = stats.compare(*a.successes(target), *b.successes(target), min_n=min_n, alpha=float(loop["alpha"]),
                        prob_threshold=float(loop["prob_threshold"]))
    if breached:
        code = "rolled_back"
    elif cmp.verdict == "not_enough_data":
        code = "unproven"
    elif cmp.verdict == "b_better":
        code = "adopted"
    elif cmp.verdict == "b_worse":
        code = "lost"
    else:
        code = "unproven"
    return {"code": code, "target": target, "slice_fraction": frac, "a": a.as_dict(), "b": b.as_dict(),
            "comparison": cmp.as_dict(),
            "guard": {"metric": "no_show_rate", "breached": breached, "reason": guard_reason,
                      "rate_a": round(a.no_shows / a.accepted, 3) if a.accepted else None,
                      "rate_b": round(b.no_shows / b.accepted, 3) if b.accepted else None,
                      "max_rise": float(loop["guard_max_rise"])}}


# ---------------------------------------------------------------- learning how to improve


FATES = ("adopted", "accepted", "unproven", "lost", "rolled_back", "rejected", "dismissed", "needs_owner")


def kind_score(st: dict) -> float:
    """Expected chance that the next proposal of this kind is worth it: a Beta(1, 1) posterior over past fates,
    where adoptions count fully, unproven half, and every other ending counts against."""
    tried = sum(int(st.get(f, 0)) for f in FATES if f != "needs_owner")
    good = int(st.get("adopted", 0)) + int(st.get("accepted", 0)) + 0.5 * int(st.get("unproven", 0))
    return round((1 + good) / (2 + tried), 4)


def rank_kinds(kind_stats: dict) -> list[tuple[str, float]]:
    """Proposal kinds, most promising first. A kind rejected again and again sinks (REQ-LRN-007)."""
    scored = [(k, kind_score(kind_stats.get(k, {}))) for k in KINDS]
    return sorted(scored, key=lambda ks: (-ks[1], KINDS[ks[0]].order))


def tune_settings(loop: dict, fates: list[str], bounds: dict[str, tuple[float, float]]) -> dict[str, tuple]:
    """How the loop wants to change its own thresholds after a cycle, clamped to the fixed bounds.
    Returns {setting: (old, new, reason_code)} for each change."""
    changes: dict[str, tuple] = {}
    if "unproven" in fates:  # slices too small to decide: look at more people next time
        lo, hi = bounds["slice_fraction"]
        new = round(min(hi, max(lo, float(loop["slice_fraction"]) + 0.05)), 3)
        if new != float(loop["slice_fraction"]):
            changes["slice_fraction"] = (float(loop["slice_fraction"]), new, "slices_too_small")
    if "rolled_back" in fates:  # a harmful change got as far as real people: be stricter
        lo, hi = bounds["guard_max_rise"]
        new = round(min(hi, max(lo, float(loop["guard_max_rise"]) - 0.01)), 3)
        if new != float(loop["guard_max_rise"]):
            changes["guard_max_rise"] = (float(loop["guard_max_rise"]), new, "harm_reached_slice")
    return changes
