# SPDX-License-Identifier: Apache-2.0
"""The estimator: within-stratum plea-vs-trial outcome comparison, by demographic group.

Unit and structure (METHOD.md sections 6 to 8):

- Unit: the case-statute (one case's sentence lines on one statute and statute
  version, collapsed). Each unit takes its case's method (plea or trial).
- Stratum: county x statute x statute version. Every comparison is made inside
  one stratum. There is no statewide figure and no figure that pools strata.
- Dimension: ``all`` (every unit in the stratum), ``race`` or ``sex``.
- Group: within a dimension, one published category, ``unknown``, or
  ``demographic_unknown``. Under ``all`` the only group is ``all``.
- Arms: plea vs trial, inside one (stratum, dimension, group).
- Outcomes: ``finite_sentence_years`` and ``life_death_share``.

Each cell carries both arms' sizes and the sizes of every group in its stratum
(``unknown`` and ``demographic_unknown`` always listed, even at zero). A cell
whose arm is below MIN_SAMPLE_N_FLOOR is INCONCLUSIVE and carries no estimate.

Group contrasts: inside one stratum and one dimension (race or sex), for every
pair of published groups, the difference between the two groups' trial-minus-
plea gaps. ``unknown`` and ``demographic_unknown`` are never a side. Each side
shows both of its arms' sizes, and the floor applies to every one of the four
arms: if any is below it, the contrast is INCONCLUSIVE and has no estimate.

Cells and contrasts are emitted in a fixed lexical order of their keys. Within a
pair, ``group_a`` is the group whose name sorts first. Nothing is sorted by an
estimate, and no field orders one stratum or group against another.
"""

from __future__ import annotations

import json
import numbers
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from itertools import combinations
from typing import Any

from . import __version__
from .cases import DEFAULT_STATUTE_VERSION_BOUNDARIES, UnitRecord, build_cases
from .demographics import (
    DEFAULT_MAX_FANOUT_RATIO,
    JoinedCase,
    check_max_fanout_ratio,
    join_cases,
    resolve_people,
)
from .governance import (
    APPROVED_LABEL,
    BASE_LABEL,
    CAUSAL_USE_WARNING,
    ESTIMAND,
    MIN_SAMPLE_N_FLOOR,
    find_forbidden_tokens,
)
from .stats import (
    cohens_d,
    cohens_h,
    fisher_exact_2x2,
    mean,
    mean_contrast,
    percentile_cont,
    sample_sd,
    share_contrast,
    two_proportion_z,
    welch_difference_ci,
    welch_t,
    wilson_ci,
    z_test_valid,
)
from .taxonomy import DEMOGRAPHIC_UNKNOWN, UNKNOWN

UNIT = "case_statute"
DIMENSIONS = ("all", "race", "sex")
CONTRAST_DIMENSIONS = ("race", "sex")
OUTCOMES = ("finite_sentence_years", "life_death_share")
ARMS = ("plea", "trial")
STATUS_OK = "OK"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"
CONTRAST_DEFINITION = (
    "group_a (trial minus plea) minus group_b (trial minus plea), inside one stratum"
)

Stratum = tuple[str, str, str]  # county, statute, statute_version


def _group_order(group: str) -> tuple[int, str]:
    if group == UNKNOWN:
        return (1, group)
    if group == DEMOGRAPHIC_UNKNOWN:
        return (2, group)
    return (0, group)


def _arm_counts(units: Sequence[UnitRecord]) -> dict[str, int]:
    return {
        "n_units": len(units),
        "n_lines": sum(u.n_lines for u in units),
        "n_life_death": sum(1 for u in units if u.life_death),
        "n_finite_term": sum(1 for u in units if u.finite_years is not None),
    }


def _finite(units: Sequence[UnitRecord]) -> list[float]:
    return [ln.finite_years for ln in units if ln.finite_years is not None]


def _finite_cell(
    plea: Sequence[UnitRecord], trial: Sequence[UnitRecord], floor: int
) -> dict[str, Any]:
    py, ty = _finite(plea), _finite(trial)
    out: dict[str, Any] = {
        "outcome": "finite_sentence_years",
        "floor_applies_to": "n_finite_term",
        "status": STATUS_INCONCLUSIVE
        if (len(py) < floor or len(ty) < floor)
        else STATUS_OK,
    }
    if out["status"] == STATUS_INCONCLUSIVE:
        out["estimate"] = None
        return out
    arms = {}
    for name, ys in (("plea", py), ("trial", ty)):
        arms[name] = {
            "mean_years": mean(ys),
            "sd_years": sample_sd(ys),
            "median_years": percentile_cont(ys, 0.5),
            "p25_years": percentile_cont(ys, 0.25),
            "p75_years": percentile_cont(ys, 0.75),
        }
    m_t, s_t, n_t = arms["trial"]["mean_years"], arms["trial"]["sd_years"], len(ty)
    m_p, s_p, n_p = arms["plea"]["mean_years"], arms["plea"]["sd_years"], len(py)
    wt = welch_t(m_t, s_t, n_t, m_p, s_p, n_p)
    ci = welch_difference_ci(m_t, s_t, n_t, m_p, s_p, n_p)
    out["estimate"] = {
        "plea": arms["plea"],
        "trial": arms["trial"],
        "trial_minus_plea_mean_years": m_t - m_p,
        "trial_minus_plea_ci95": list(ci) if ci else None,
        "ci_method": "welch_satterthwaite_t",
        "welch_t": wt[0] if wt else None,
        "p_value": wt[1] if wt else None,
        "cohens_d": cohens_d(m_t, s_t, n_t, m_p, s_p, n_p),
    }
    return out


def _share_cell(
    plea: Sequence[UnitRecord], trial: Sequence[UnitRecord], floor: int
) -> dict[str, Any]:
    n_p, n_t = len(plea), len(trial)
    s_p = sum(1 for ln in plea if ln.life_death)
    s_t = sum(1 for ln in trial if ln.life_death)
    out: dict[str, Any] = {
        "outcome": "life_death_share",
        "floor_applies_to": "n_units",
        "status": STATUS_INCONCLUSIVE if (n_p < floor or n_t < floor) else STATUS_OK,
    }
    if out["status"] == STATUS_INCONCLUSIVE:
        out["estimate"] = None
        return out
    p_p, p_t = s_p / n_p, s_t / n_t
    est: dict[str, Any] = {
        "plea": {"share": p_p, "ci95": list(wilson_ci(s_p, n_p))},
        "trial": {"share": p_t, "ci95": list(wilson_ci(s_t, n_t))},
        "ci_method": "wilson_score",
        "trial_minus_plea_share": p_t - p_p,
        "cohens_h": cohens_h(p_t, p_p),
        "test": None,
        "z": None,
        "p_value": None,
    }
    if z_test_valid(s_t, n_t, s_p, n_p):
        zt = two_proportion_z(s_t, n_t, s_p, n_p)
        if zt is not None:
            est["test"] = "two_proportion_z_pooled"
            est["z"], est["p_value"] = zt
    else:
        est["test"] = "fisher_exact_two_sided"
        est["p_value"] = fisher_exact_2x2(s_t, n_t - s_t, s_p, n_p - s_p)
    out["estimate"] = est
    return out


def _finite_contrast(
    a: Mapping[str, Sequence[UnitRecord]],
    b: Mapping[str, Sequence[UnitRecord]],
    floor: int,
) -> dict[str, Any]:
    ys = {
        (side, arm): _finite(grp[arm])
        for side, grp in (("a", a), ("b", b))
        for arm in ARMS
    }
    out: dict[str, Any] = {
        "outcome": "finite_sentence_years",
        "floor_applies_to": "n_finite_term",
        "status": STATUS_INCONCLUSIVE
        if any(len(v) < floor for v in ys.values())
        else STATUS_OK,
    }
    if out["status"] == STATUS_INCONCLUSIVE:
        out["estimate"] = None
        return out
    m = {k: mean(v) for k, v in ys.items()}
    sd = {k: sample_sd(v) for k, v in ys.items()}
    coef = {
        ("a", "trial"): 1.0,
        ("a", "plea"): -1.0,
        ("b", "trial"): -1.0,
        ("b", "plea"): 1.0,
    }
    res = mean_contrast([(coef[k], m[k], sd[k], len(ys[k])) for k in sorted(coef)])
    ci = None if res["ci_low"] is None else [res["ci_low"], res["ci_high"]]
    out["estimate"] = {
        "group_a_trial_minus_plea_mean_years": m[("a", "trial")] - m[("a", "plea")],
        "group_b_trial_minus_plea_mean_years": m[("b", "trial")] - m[("b", "plea")],
        "difference_years": res["estimate"],
        "difference_ci95": ci,
        "ci_method": "welch_satterthwaite_t",
        "t": res["t"],
        "df": res["df"],
        "p_value": res["p_value"],
    }
    return out


def _share_contrast(
    a: Mapping[str, Sequence[UnitRecord]],
    b: Mapping[str, Sequence[UnitRecord]],
    floor: int,
) -> dict[str, Any]:
    n = {
        (side, arm): len(grp[arm]) for side, grp in (("a", a), ("b", b)) for arm in ARMS
    }
    s = {
        (side, arm): sum(1 for ln in grp[arm] if ln.life_death)
        for side, grp in (("a", a), ("b", b))
        for arm in ARMS
    }
    out: dict[str, Any] = {
        "outcome": "life_death_share",
        "floor_applies_to": "n_units",
        "status": STATUS_INCONCLUSIVE
        if any(v < floor for v in n.values())
        else STATUS_OK,
    }
    if out["status"] == STATUS_INCONCLUSIVE:
        out["estimate"] = None
        return out
    share = {k: s[k] / n[k] for k in n}
    coef = {
        ("a", "trial"): 1.0,
        ("a", "plea"): -1.0,
        ("b", "trial"): -1.0,
        ("b", "plea"): 1.0,
    }
    res = share_contrast([(coef[k], s[k], n[k]) for k in sorted(coef)])
    reported = res["z"] is not None
    out["estimate"] = {
        "group_a_trial_minus_plea_share": share[("a", "trial")] - share[("a", "plea")],
        "group_b_trial_minus_plea_share": share[("b", "trial")] - share[("b", "plea")],
        "difference_share": res["estimate"],
        "difference_ci95": [res["ci_low"], res["ci_high"]] if reported else None,
        "ci_method": "wald_unpooled_normal",
        "test": "wald_unpooled_z" if reported else None,
        "z": res["z"],
        "p_value": res["p_value"],
    }
    return out


def _group_of(jc: JoinedCase, dimension: str) -> str:
    if dimension == "all":
        return "all"
    return jc.race if dimension == "race" else jc.sex


class ForbiddenTokenError(ValueError):
    """The assembled report breaks the language rule; it must not be emitted.

    ``violations`` maps every offending JSON path to its tokens; the message
    names every distinct token, the number of paths and the first of them.
    """

    MAX_PATHS_IN_MESSAGE = 20

    def __init__(self, violations: Mapping[str, Sequence[str]]) -> None:
        self.violations = {p: list(t) for p, t in violations.items()}
        tokens = sorted({t for ts in self.violations.values() for t in ts})
        shown = list(self.violations.items())[: self.MAX_PATHS_IN_MESSAGE]
        where = "; ".join(f"{p}: {t}" for p, t in shown)
        more = len(self.violations) - len(shown)
        super().__init__(
            f"the report contains forbidden tokens {tokens} at "
            f"{len(self.violations)} JSON path(s), so no report is produced: "
            f"{where}" + (f"; and {more} more" if more else "")
        )


_WARNING_PATH = "$.causal_use_warning"


def _member_path(path: str, key: str) -> str:
    return f"{path}.{key}" if key.isidentifier() else f"{path}[{json.dumps(key)}]"


def check_report_language(report: Mapping[str, Any]) -> None:
    """Apply the language rule to every string in an assembled report.

    Keys and values are checked, input-derived ones included (county, statute,
    race and sex labels). The only exemption is the exact CAUSAL_USE_WARNING
    text in the ``causal_use_warning`` field. Any hit raises
    ForbiddenTokenError naming each JSON path and its tokens; nothing is
    relabelled (METHOD.md section 2).
    """
    found: dict[str, list[str]] = {}
    seen: dict[str, list[str]] = {}

    def check(text: str, where: str) -> None:
        if text not in seen:
            seen[text] = find_forbidden_tokens(text, exempt=())
        if seen[text]:
            found[where] = seen[text]

    def walk(node: Any, path: str) -> None:
        if isinstance(node, Mapping):
            for key, value in node.items():
                child = _member_path(path, str(key))
                check(str(key), f"{child} (key)")
                walk(value, child)
        elif isinstance(node, (list, tuple)):
            for i, value in enumerate(node):
                walk(value, f"{path}[{i}]")
        elif isinstance(node, str):
            if path == _WARNING_PATH and node == CAUSAL_USE_WARNING:
                return
            check(node, path)

    walk(report, "$")
    if found:
        raise ForbiddenTokenError(found)


def check_min_sample_n_floor(floor: object) -> None:
    """Refuse a floor that is not an integer of at least MIN_SAMPLE_N_FLOOR.

    The floor may be raised, never lowered. A float is refused outright: NaN
    compares False against every count, so it would pass a `< 250` check and
    then mark every cell OK however small; the report schema types the floor
    as an integer.
    """
    if (
        isinstance(floor, bool)
        or not isinstance(floor, numbers.Integral)
        or floor < MIN_SAMPLE_N_FLOOR
    ):
        raise ValueError(
            "min_sample_n_floor must be an integer of at least "
            f"{MIN_SAMPLE_N_FLOOR} (it may be raised, never lowered); got {floor!r}"
        )


def build_report_from_units(
    units: Sequence[UnitRecord],
    joined: Sequence[JoinedCase],
    *,
    floor: int = MIN_SAMPLE_N_FLOOR,
    coverage: Mapping[str, Any] | None = None,
    county_coverage: Mapping[str, Mapping[str, int]] | None = None,
    statute_version_boundaries: Sequence[str] = DEFAULT_STATUTE_VERSION_BOUNDARIES,
) -> dict[str, Any]:
    check_min_sample_n_floor(floor)
    person_of = {(jc.case.county, jc.case.case_number): jc for jc in joined}

    # stratum -> dimension -> group -> arm -> case-statute units
    tree: dict[Stratum, dict[str, dict[str, dict[str, list[UnitRecord]]]]] = (
        defaultdict(
            lambda: defaultdict(lambda: defaultdict(lambda: {a: [] for a in ARMS}))
        )
    )
    n_units_unjoined = 0
    for ln in units:
        jc = person_of.get(ln.case_key)
        if jc is None:
            n_units_unjoined += 1  # a fan-out case excluded by the join
            continue
        stratum = (ln.county, ln.statute, ln.statute_version)
        for dim in DIMENSIONS:
            tree[stratum][dim][_group_of(jc, dim)][ln.method].append(ln)

    cells: list[dict[str, Any]] = []
    contrasts: list[dict[str, Any]] = []
    for stratum in sorted(tree):
        county, statute, version = stratum
        cov = dict((county_coverage or {}).get(county, {}))
        for dim in DIMENSIONS:
            groups = tree[stratum][dim]
            if dim != "all":
                for bucket in (UNKNOWN, DEMOGRAPHIC_UNKNOWN):
                    groups.setdefault(bucket, {a: [] for a in ARMS})
            ordered = sorted(groups, key=_group_order)
            group_sizes = {
                g: {arm: len(groups[g][arm]) for arm in ARMS} for g in ordered
            }
            base = {
                "county": county,
                "statute": statute,
                "statute_version": version,
                "dimension": dim,
            }
            for group in ordered:
                plea, trial = groups[group]["plea"], groups[group]["trial"]
                if not plea and not trial:
                    continue  # listed in group_sizes at zero; no cell to compute
                for outcome_cell in (
                    _finite_cell(plea, trial, floor),
                    _share_cell(plea, trial, floor),
                ):
                    cells.append(
                        {
                            **base,
                            "group": group,
                            "label": BASE_LABEL if dim == "all" else APPROVED_LABEL,
                            "arms": {
                                "plea": _arm_counts(plea),
                                "trial": _arm_counts(trial),
                            },
                            "group_sizes": group_sizes,
                            "county_statute_coverage": cov,
                            "min_sample_n_floor": floor,
                            **outcome_cell,
                        }
                    )
            if dim not in CONTRAST_DIMENSIONS:
                continue
            published = [
                g
                for g in ordered
                if g not in (UNKNOWN, DEMOGRAPHIC_UNKNOWN)
                and (groups[g]["plea"] or groups[g]["trial"])
            ]
            for group_a, group_b in combinations(sorted(published), 2):
                a, b = groups[group_a], groups[group_b]
                for outcome_contrast in (
                    _finite_contrast(a, b, floor),
                    _share_contrast(a, b, floor),
                ):
                    contrasts.append(
                        {
                            **base,
                            "group_a": group_a,
                            "group_b": group_b,
                            "label": APPROVED_LABEL,
                            "contrast": CONTRAST_DEFINITION,
                            "sides": {
                                "group_a": {arm: _arm_counts(a[arm]) for arm in ARMS},
                                "group_b": {arm: _arm_counts(b[arm]) for arm in ARMS},
                            },
                            "group_sizes": group_sizes,
                            "min_sample_n_floor": floor,
                            **outcome_contrast,
                        }
                    )

    cov_out = dict(coverage or {})
    cov_out["case_statute_units_of_fanout_cases_excluded"] = n_units_unjoined
    report = {
        "method_version": __version__,
        "estimand": ESTIMAND,
        "causal_use_warning": CAUSAL_USE_WARNING,
        "min_sample_n_floor": floor,
        "unit_of_analysis": UNIT,
        "strata": ["county", "statute", "statute_version"],
        "statute_version_boundaries": list(statute_version_boundaries),
        "dimensions": list(DIMENSIONS),
        "outcomes": list(OUTCOMES),
        "coverage": cov_out,
        "cells": cells,
        "group_contrasts": contrasts,
    }
    check_report_language(report)
    return report


def build_report(
    charge_dispositions: Iterable[Mapping[str, Any]],
    sentence_lines: Iterable[Mapping[str, Any]],
    person_demographics: Iterable[Mapping[str, Any]],
    *,
    floor: int = MIN_SAMPLE_N_FLOOR,
    max_fanout_ratio: float = DEFAULT_MAX_FANOUT_RATIO,
    statute_version_boundaries: Sequence[str] = DEFAULT_STATUTE_VERSION_BOUNDARIES,
) -> dict[str, Any]:
    """Run the whole method on three input tables (see schema/)."""
    check_min_sample_n_floor(floor)
    check_max_fanout_ratio(max_fanout_ratio)
    built = build_cases(
        charge_dispositions,
        sentence_lines,
        statute_version_boundaries=statute_version_boundaries,
    )
    resolution = resolve_people(person_demographics)
    joined = join_cases(built.cases, resolution, max_fanout_ratio=max_fanout_ratio)
    coverage = {"cases_and_lines": built.coverage, "demographic_join": joined.coverage}
    return build_report_from_units(
        built.units,
        joined.joined,
        floor=floor,
        coverage=coverage,
        county_coverage=built.county_coverage,
        statute_version_boundaries=built.coverage["statute_version_boundaries"],
    )


def render_json(report: Mapping[str, Any]) -> str:
    return (
        json.dumps(
            report, indent=2, sort_keys=False, ensure_ascii=False, allow_nan=False
        )
        + "\n"
    )
