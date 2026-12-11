# SPDX-License-Identifier: Apache-2.0
"""Statistical primitives (the report family's contract; see METHOD.md section 6).

- Proportions: Wilson score 95% interval per arm; pooled two-sided
  two-proportion z with no continuity correction; a small-arm validity guard
  (expected successes and failures >= 5 in both arms) with Fisher's exact test
  as the named remedy when the guard fails; Cohen's h.
- Sentence length: Welch's t (unequal variances) with its two-sided p; the
  Welch-Satterthwaite 95% interval on the difference of means; Cohen's d with
  the pooled standard deviation; median and quartiles by linear interpolation
  between adjacent sorted values at position fraction * (n - 1).
- Group contrasts (the difference between two groups' trial-minus-plea gaps):
  a contrast of four means with a Welch-Satterthwaite t interval, and a
  contrast of four shares with an unpooled normal interval and a small-count
  guard (METHOD.md section 8).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from scipy.stats import t as student_t
from scipy.stats import ttest_ind_from_stats

Z_975 = 1.959963984540054
SMALL_ARM_EXPECTED_MIN = 5


# --------------------------------------------------------------------------- proportions


def wilson_ci(successes: int, n: int, z: float = Z_975) -> tuple[float, float]:
    """Wilson score interval. Requires n > 0 and 0 <= successes <= n."""
    if n <= 0 or successes < 0 or successes > n:
        raise ValueError("invalid counts for a proportion interval")
    p = successes / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / denom
    lower = 0.0 if successes == 0 else max(0.0, center - half)
    upper = 1.0 if successes == n else min(1.0, center + half)
    return (lower, upper)


def _norm_sf(x: float) -> float:
    return 0.5 * math.erfc(x / math.sqrt(2))


def two_proportion_z(s1: int, n1: int, s2: int, n2: int) -> tuple[float, float] | None:
    """Pooled two-sided z for p1 - p2, no continuity correction. None if undefined."""
    if n1 <= 0 or n2 <= 0:
        return None
    p_pool = (s1 + s2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    if se == 0:
        return None
    z = (s1 / n1 - s2 / n2) / se
    return (z, 2 * _norm_sf(abs(z)))


def z_test_valid(
    s1: int, n1: int, s2: int, n2: int, expected_min: int = SMALL_ARM_EXPECTED_MIN
) -> bool:
    """True when expected successes and failures under the pooled rate are >= 5 in both arms."""
    if n1 <= 0 or n2 <= 0:
        return False
    p_pool = (s1 + s2) / (n1 + n2)
    return all(
        n * p_pool >= expected_min and n * (1 - p_pool) >= expected_min
        for n in (n1, n2)
    )


def fisher_exact_2x2(a: int, b: int, c: int, d: int) -> float | None:
    """Two-sided Fisher's exact p for [[a, b], [c, d]]; None if an arm (row) is empty.

    When both arms are non-empty but the pooled count k is 0 or n, the margins
    admit exactly one table, so the sum below gives p = 1.0 (as SciPy does).
    """
    n1, n2, k, n = a + b, c + d, a + c, a + b + c + d
    if n1 == 0 or n2 == 0:
        return None
    denom = math.comb(n, n1)
    p_obs = math.comb(k, a) * math.comb(n - k, n1 - a) / denom
    tol = p_obs * (1 + 1e-9)
    total = 0.0
    for x in range(max(0, k - n2), min(n1, k) + 1):
        px = math.comb(k, x) * math.comb(n - k, n1 - x) / denom
        if px <= tol:
            total += px
    return min(1.0, total)


def cohens_h(p1: float, p2: float) -> float:
    p1 = min(1.0, max(0.0, p1))
    p2 = min(1.0, max(0.0, p2))
    return 2 * math.asin(math.sqrt(p1)) - 2 * math.asin(math.sqrt(p2))


# --------------------------------------------------------------------------- continuous


def mean(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("mean of an empty sequence")
    return math.fsum(values) / len(values)


def sample_sd(values: Sequence[float]) -> float | None:
    """Sample standard deviation (n - 1 denominator); None when n < 2."""
    n = len(values)
    if n < 2:
        return None
    m = mean(values)
    return math.sqrt(math.fsum((v - m) ** 2 for v in values) / (n - 1))


def percentile_cont(values: Sequence[float], fraction: float) -> float:
    """Linear-interpolation percentile at position fraction * (n - 1) of the sorted values."""
    if not values:
        raise ValueError("percentile of an empty sequence")
    if not 0.0 <= fraction <= 1.0:
        raise ValueError("fraction must be in [0, 1]")
    s = sorted(values)
    pos = fraction * (len(s) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def welch_t(
    mean1: float, sd1: float | None, n1: int, mean2: float, sd2: float | None, n2: int
) -> tuple[float, float] | None:
    """Welch's t for mean1 - mean2 with its two-sided p; None when undefined."""
    if sd1 is None or sd2 is None or n1 < 2 or n2 < 2 or (sd1 == 0 and sd2 == 0):
        return None
    res = ttest_ind_from_stats(
        mean1=mean1,
        std1=sd1,
        nobs1=n1,
        mean2=mean2,
        std2=sd2,
        nobs2=n2,
        equal_var=False,
    )
    t_stat, p = float(res.statistic), float(res.pvalue)
    if not (math.isfinite(t_stat) and math.isfinite(p)):
        return None
    return (t_stat, p)


def welch_difference_ci(
    mean1: float,
    sd1: float | None,
    n1: int,
    mean2: float,
    sd2: float | None,
    n2: int,
    confidence: float = 0.95,
) -> tuple[float, float] | None:
    """Welch-Satterthwaite interval for mean1 - mean2; None when undefined."""
    if sd1 is None or sd2 is None or n1 < 2 or n2 < 2:
        return None
    v1 = sd1 * sd1 / n1
    v2 = sd2 * sd2 / n2
    se_sq = v1 + v2
    if se_sq <= 0:
        return None
    dof_denom = v1 * v1 / (n1 - 1) + v2 * v2 / (n2 - 1)
    if dof_denom <= 0:
        return None
    dof = se_sq * se_sq / dof_denom
    crit = float(student_t.ppf(1.0 - (1.0 - confidence) / 2.0, dof))
    half = crit * math.sqrt(se_sq)
    diff = mean1 - mean2
    return (diff - half, diff + half)


def cohens_d(
    mean1: float, sd1: float | None, n1: int, mean2: float, sd2: float | None, n2: int
) -> float | None:
    """Cohen's d with the pooled standard deviation; None when undefined."""
    if sd1 is None or sd2 is None or n1 < 2 or n2 < 2:
        return None
    pooled_var = ((n1 - 1) * sd1**2 + (n2 - 1) * sd2**2) / (n1 + n2 - 2)
    if pooled_var <= 0:
        return None
    d = (mean1 - mean2) / math.sqrt(pooled_var)
    return d if math.isfinite(d) else None


# --------------------------------------------------------------------------- group contrasts
#
# A group contrast is a linear combination of independent arm summaries:
# (trial_A - plea_A) - (trial_B - plea_B), coefficients (+1, -1, -1, +1). The
# four arms are disjoint sets of sentence lines, so their summaries are treated
# as independent.


def mean_contrast(
    terms: Sequence[tuple[float, float, float | None, int]],
    confidence: float = 0.95,
) -> dict[str, float | None]:
    """Contrast of means with unequal variances.

    ``terms`` are (coefficient, mean, sd, n). The estimate is sum(c * mean). Its
    standard error is sqrt(sum(c^2 * sd^2 / n)); the degrees of freedom are the
    Welch-Satterthwaite value (sum v)^2 / sum(v^2 / (n - 1)) with v = c^2 sd^2 / n.
    Returns the estimate always, and the t-based interval, t and two-sided p when
    they are defined (every sd known, every n >= 2, standard error > 0).
    """
    estimate = sum(c * m for c, m, _sd, _n in terms)
    out: dict[str, float | None] = {
        "estimate": estimate,
        "ci_low": None,
        "ci_high": None,
        "t": None,
        "df": None,
        "p_value": None,
    }
    if any(sd is None or n < 2 for _c, _m, sd, n in terms):
        return out
    v = [c * c * sd * sd / n for c, _m, sd, n in terms]  # type: ignore[operator]
    se_sq = sum(v)
    denom = sum(vi * vi / (n - 1) for vi, (_c, _m, _sd, n) in zip(v, terms))
    if se_sq <= 0 or denom <= 0:
        return out
    df = se_sq * se_sq / denom
    se = math.sqrt(se_sq)
    crit = float(student_t.ppf(1.0 - (1.0 - confidence) / 2.0, df))
    t_stat = estimate / se
    out.update(
        ci_low=estimate - crit * se,
        ci_high=estimate + crit * se,
        t=t_stat,
        df=df,
        p_value=float(2.0 * student_t.sf(abs(t_stat), df)),
    )
    return out


def share_contrast(
    terms: Sequence[tuple[float, int, int]],
    z: float = Z_975,
    count_min: int = SMALL_ARM_EXPECTED_MIN,
) -> dict[str, float | None]:
    """Contrast of proportions, unpooled normal (Wald) standard error.

    ``terms`` are (coefficient, successes, n). The estimate is sum(c * s / n); the
    standard error is sqrt(sum(c^2 * p (1 - p) / n)). The interval, z and two-sided
    p are reported only when every arm has at least ``count_min`` successes and
    ``count_min`` failures; otherwise only the estimate is returned.
    """
    if any(n <= 0 for _c, _s, n in terms):
        raise ValueError("every arm of a share contrast needs n > 0")
    estimate = sum(c * s / n for c, s, n in terms)
    out: dict[str, float | None] = {
        "estimate": estimate,
        "ci_low": None,
        "ci_high": None,
        "z": None,
        "p_value": None,
    }
    if any(s < count_min or n - s < count_min for _c, s, n in terms):
        return out
    se = math.sqrt(sum(c * c * (s / n) * (1 - s / n) / n for c, s, n in terms))
    if se <= 0:
        return out
    z_stat = estimate / se
    out.update(
        ci_low=estimate - z * se,
        ci_high=estimate + z * se,
        z=z_stat,
        p_value=2 * _norm_sf(abs(z_stat)),
    )
    return out
