"""Statistics for evidence-based improvement (ADR-030). Plain, deterministic code; no models.

Everything the learning loop decides goes through these helpers, so a change is adopted only when the data
supports it:

* `wilson`          95% confidence interval for a rate, honest even for small samples.
* `two_proportion`  two-sided z-test: is version B's rate different from version A's?
* `prob_b_beats_a`  Bayesian view: with uniform priors, how likely is B's true rate above A's?
                    (fixed-seed Monte Carlo, so the same data always gives the same answer)
* `sample_size`     how many people each version needs before a difference of a given size can be detected.
* `compare`         combines the above into one verdict with a plain-language reason.
* `guard_breached`  a guard metric (e.g. no-show rate) got worse by more than allowed: stop the rollout.
"""

from __future__ import annotations

import functools
import math
import random
from dataclasses import dataclass
from statistics import NormalDist

Z95 = NormalDist().inv_cdf(0.975)  # 1.959963…
MIN_SAMPLE = 30  # below this, rates are shown as "not enough data" and nothing is decided


def rate(successes: int, n: int) -> float | None:
    return successes / n if n else None


def wilson(successes: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval. Returns (0, 1) when there is no data."""
    if n <= 0:
        return 0.0, 1.0
    if not 0 <= successes <= n:
        raise ValueError("successes must be between 0 and n")
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def two_proportion(s_a: int, n_a: int, s_b: int, n_b: int) -> tuple[float, float]:
    """Pooled two-proportion z-test. Returns (z, two-sided p-value). z > 0 means B's rate is higher."""
    if n_a <= 0 or n_b <= 0:
        return 0.0, 1.0
    pooled = (s_a + s_b) / (n_a + n_b)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    if se == 0:
        return 0.0, 1.0
    z = (s_b / n_b - s_a / n_a) / se
    return z, 2 * (1 - NormalDist().cdf(abs(z)))


@functools.lru_cache(maxsize=4096)  # pure and deterministic: same counts, same answer
def prob_b_beats_a(s_a: int, n_a: int, s_b: int, n_b: int, draws: int = 20_000, seed: int = 7) -> float:
    """P(rate_B > rate_A) with Beta(1 + successes, 1 + failures) posteriors. Deterministic (fixed seed)."""
    rng = random.Random(seed)
    wins = 0
    for _ in range(draws):
        if rng.betavariate(1 + s_b, 1 + n_b - s_b) > rng.betavariate(1 + s_a, 1 + n_a - s_a):
            wins += 1
    return wins / draws


def sample_size(base_rate: float, min_effect: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """People needed in *each* version to detect an absolute change of `min_effect` from `base_rate`."""
    if not 0 < base_rate < 1 or min_effect <= 0 or not 0 < base_rate + min_effect < 1:
        raise ValueError("rates must stay strictly between 0 and 1 and the effect must be positive")
    p1, p2 = base_rate, base_rate + min_effect
    pbar = (p1 + p2) / 2
    za, zb = NormalDist().inv_cdf(1 - alpha / 2), NormalDist().inv_cdf(power)
    n = (za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / min_effect ** 2
    return math.ceil(n)


@dataclass
class Comparison:
    verdict: str  # not_enough_data | b_better | b_worse | no_clear_difference
    reason: str
    rate_a: float | None
    rate_b: float | None
    ci_a: tuple[float, float]
    ci_b: tuple[float, float]
    p_value: float
    prob_b_better: float

    def as_dict(self) -> dict:
        return {"verdict": self.verdict, "reason": self.reason, "rate_a": self.rate_a, "rate_b": self.rate_b,
                "ci_a": list(self.ci_a), "ci_b": list(self.ci_b), "p_value": round(self.p_value, 4),
                "prob_b_better": round(self.prob_b_better, 3)}


def compare(s_a: int, n_a: int, s_b: int, n_b: int, *, min_n: int = MIN_SAMPLE, alpha: float = 0.05,
            prob_threshold: float = 0.95) -> Comparison:
    """B is called better (or worse) only when both the z-test and the Bayesian view agree."""
    ra, rb = rate(s_a, n_a), rate(s_b, n_b)
    ci_a, ci_b = wilson(s_a, n_a), wilson(s_b, n_b)
    if n_a < min_n or n_b < min_n:
        return Comparison("not_enough_data", f"Each version needs at least {min_n} people; have {n_a} and {n_b}.",
                          ra, rb, ci_a, ci_b, 1.0, 0.5)
    _, p = two_proportion(s_a, n_a, s_b, n_b)
    pb = prob_b_beats_a(s_a, n_a, s_b, n_b)
    if p < alpha and pb >= prob_threshold:
        return Comparison("b_better", f"B is higher ({rb:.0%} vs {ra:.0%}, p = {p:.3f}, {pb:.0%} likely better).",
                          ra, rb, ci_a, ci_b, p, pb)
    if p < alpha and pb <= 1 - prob_threshold:
        return Comparison("b_worse", f"B is lower ({rb:.0%} vs {ra:.0%}, p = {p:.3f}).", ra, rb, ci_a, ci_b, p, pb)
    return Comparison("no_clear_difference", f"No clear difference yet ({rb:.0%} vs {ra:.0%}, p = {p:.2f}).",
                      ra, rb, ci_a, ci_b, p, pb)


def guard_breached(base_bad: int, base_n: int, new_bad: int, new_n: int, max_rise: float,
                   min_n: int = MIN_SAMPLE) -> tuple[bool, str]:
    """A guard metric counts bad outcomes (no-shows, cancellations, denials). The rollout stops when the new
    rate is higher than the baseline by more than `max_rise` and the rise is not just noise (the new rate's
    lower confidence bound is above the baseline rate)."""
    if new_n < min_n or base_n <= 0:
        return False, f"Not enough data to judge the guard yet ({new_n} of {min_n})."
    base, new = base_bad / base_n, new_bad / new_n
    low, _ = wilson(new_bad, new_n)
    if new - base > max_rise and low > base:
        return True, f"Rose from {base:.0%} to {new:.0%}, more than the allowed {max_rise:.0%}."
    return False, f"Within bounds ({base:.0%} → {new:.0%}, allowed rise {max_rise:.0%})."
