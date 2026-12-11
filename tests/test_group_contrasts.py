# SPDX-License-Identifier: Apache-2.0
"""Group-vs-group contrasts: the difference between two groups' trial-minus-plea gaps."""

from __future__ import annotations

import math
from itertools import product

import numpy as np
import pytest
from helpers import Tables, contrasts
from scipy import stats as sps
from trial_penalty_method import (
    APPROVED_LABEL,
    build_report,
    find_forbidden_tokens,
    render_json,
)
from trial_penalty_method.fixture import generate

A, B, C3 = "Synthetic Group A", "Synthetic Group B", "Synthetic Group C"


def _four_arms(n: dict[tuple[str, str], int], **extra) -> dict:
    t = Tables()
    years = {
        ("A", "plea"): 4.0,
        ("A", "trial"): 9.0,
        ("B", "plea"): 4.5,
        ("B", "trial"): 7.0,
    }
    for (g, arm), count in n.items():
        t.add_cases(
            count,
            method=arm,
            race=A if g == "A" else B,
            years=years[(g, arm)],
            life_every=10,
            **extra,
        )
    return build_report(**t.as_kwargs())


FULL = {
    ("A", "plea"): 300,
    ("A", "trial"): 300,
    ("B", "plea"): 300,
    ("B", "trial"): 300,
}


@pytest.mark.parametrize("short", list(product(("A", "B"), ("plea", "trial"))))
def test_floor_applies_to_every_arm_of_both_sides(short: tuple[str, str]) -> None:
    # 249 units in one arm: the share contrast (floor on units) is INCONCLUSIVE.
    rep = _four_arms({**FULL, short: 249})
    share = contrasts(rep, dimension="race", outcome="life_death_share")
    assert len(share) == 1 and share[0]["status"] == "INCONCLUSIVE"
    assert share[0]["estimate"] is None
    # life_every=10 leaves 9 of every 10 units finite, so 249 units are well under
    # 250 finite terms too.
    finite = contrasts(rep, dimension="race", outcome="finite_sentence_years")
    assert finite[0]["status"] == "INCONCLUSIVE" and finite[0]["estimate"] is None


@pytest.mark.parametrize(
    ("n_units", "life_every", "outcome"),
    [
        (250, 0, "life_death_share"),  # exactly 250 units per arm
        (260, 26, "finite_sentence_years"),  # 10 life units: exactly 250 finite per arm
    ],
)
def test_exactly_250_in_every_arm_is_ok(
    n_units: int, life_every: int, outcome: str
) -> None:
    t = Tables()
    for g, arm in product((A, B), ("plea", "trial")):
        t.add_cases(
            n_units,
            method=arm,
            race=g,
            years=6.0 if arm == "trial" else 4.0,
            life_every=life_every,
        )
    rep = build_report(**t.as_kwargs())
    (c,) = contrasts(rep, dimension="race", outcome=outcome)
    assert c["status"] == "OK" and c["estimate"] is not None
    for side in ("group_a", "group_b"):
        for arm in ("plea", "trial"):
            assert c["sides"][side][arm][c["floor_applies_to"]] == 250


def test_finite_floor_counts_finite_terms_per_arm() -> None:
    t = Tables()
    for g, arm in product((A, B), ("plea", "trial")):
        t.add_cases(300, method=arm, race=g)
    t.add_cases(260, method="trial", race=C3, life_every=5)  # 208 finite
    t.add_cases(300, method="plea", race=C3)
    rep = build_report(**t.as_kwargs())
    (finite,) = contrasts(rep, group_a=A, group_b=C3, outcome="finite_sentence_years")
    (share,) = contrasts(rep, group_a=A, group_b=C3, outcome="life_death_share")
    assert finite["sides"]["group_b"]["trial"]["n_finite_term"] == 208
    assert finite["status"] == "INCONCLUSIVE"
    assert share["status"] == "OK"


def test_unknown_buckets_are_never_a_side() -> None:
    t = Tables()
    for arm in ("plea", "trial"):
        t.add_cases(300, method=arm, race=A, sex="M")
        t.add_cases(300, method=arm, race="Not Reported", sex="U")  # unknown
        t.add_cases(300, method=arm, with_person=False)  # demographic_unknown
    rep = build_report(**t.as_kwargs())
    for c in rep["group_contrasts"]:
        assert {c["group_a"], c["group_b"]}.isdisjoint(
            {"unknown", "demographic_unknown"}
        )
    # Only one published group per dimension: nothing to contrast.
    assert rep["group_contrasts"] == []
    # The unknown groups still get their own plea-vs-trial cells.
    assert {c["group"] for c in rep["cells"] if c["dimension"] == "race"} == {
        A,
        "unknown",
        "demographic_unknown",
    }


def test_both_sides_sizes_and_all_group_sizes_are_in_every_contrast() -> None:
    rep = _four_arms(FULL)
    for c in rep["group_contrasts"]:
        assert set(c["sides"]) == {"group_a", "group_b"}
        for side in c["sides"].values():
            assert set(side) == {"plea", "trial"}
            for counts in side.values():
                assert set(counts) == {
                    "n_units",
                    "n_lines",
                    "n_life_death",
                    "n_finite_term",
                }
        sizes = c["group_sizes"]
        for key, side in (("group_a", "group_a"), ("group_b", "group_b")):
            g = c[key]
            assert sizes[g] == {
                arm: c["sides"][side][arm]["n_units"] for arm in ("plea", "trial")
            }
        assert "unknown" in sizes and "demographic_unknown" in sizes


def test_contrasts_only_for_race_and_sex_and_carry_the_approved_label() -> None:
    rep = build_report(**generate())
    assert rep["group_contrasts"]
    assert {c["dimension"] for c in rep["group_contrasts"]} == {"race", "sex"}
    assert {c["label"] for c in rep["group_contrasts"]} == {APPROVED_LABEL}
    assert {c["status"] for c in rep["group_contrasts"]} == {"OK", "INCONCLUSIVE"}
    for c in rep["group_contrasts"]:
        assert c["county"] and c["statute"] and c["statute_version"]
        if c["status"] == "INCONCLUSIVE":
            assert c["estimate"] is None


def test_pair_direction_is_lexical_not_by_size() -> None:
    small_gap_first = _four_arms(FULL)  # A gap 5.0, B gap 2.5
    t = Tables()
    years = {
        ("A", "plea"): 4.0,
        ("A", "trial"): 5.0,
        ("B", "plea"): 4.0,
        ("B", "trial"): 12.0,
    }
    for (g, arm), y in years.items():
        t.add_cases(300, method=arm, race=A if g == "A" else B, years=y)
    big_gap_second = build_report(**t.as_kwargs())
    for rep in (small_gap_first, big_gap_second):
        for c in contrasts(rep, dimension="race"):
            assert (c["group_a"], c["group_b"]) == (A, B)
    (d1,) = contrasts(
        small_gap_first, dimension="race", outcome="finite_sentence_years"
    )
    (d2,) = contrasts(big_gap_second, dimension="race", outcome="finite_sentence_years")
    assert d1["estimate"]["difference_years"] > 0 > d2["estimate"]["difference_years"]


def test_finite_contrast_matches_an_independent_computation() -> None:
    rep = _four_arms(FULL)
    (c,) = contrasts(rep, dimension="race", outcome="finite_sentence_years")
    est = c["estimate"]

    def arm(base: float, n: int) -> np.ndarray:
        # Rebuild the helper's values: years + (i % 7) * 0.5, life every 10th line.
        vals = [base + (i % 7) * 0.5 for i in range(n) if i % 10 != 0]
        return np.array(vals)

    x = {
        ("A", "trial"): arm(9.0, 300),
        ("A", "plea"): arm(4.0, 300),
        ("B", "trial"): arm(7.0, 300),
        ("B", "plea"): arm(4.5, 300),
    }
    m = {k: float(v.mean()) for k, v in x.items()}
    v = {k: float(x[k].var(ddof=1)) / len(x[k]) for k in x}
    diff = (m[("A", "trial")] - m[("A", "plea")]) - (
        m[("B", "trial")] - m[("B", "plea")]
    )
    se = math.sqrt(sum(v.values()))
    df = sum(v.values()) ** 2 / sum(v[k] ** 2 / (len(x[k]) - 1) for k in x)
    crit = sps.t.ppf(0.975, df)
    assert est["difference_years"] == pytest.approx(diff, rel=1e-12)
    assert est["df"] == pytest.approx(df, rel=1e-12)
    assert est["difference_ci95"] == pytest.approx(
        [diff - crit * se, diff + crit * se], rel=1e-12
    )
    assert est["t"] == pytest.approx(diff / se, rel=1e-12)
    assert est["p_value"] == pytest.approx(
        2 * sps.t.sf(abs(diff / se), df), rel=1e-9, abs=1e-300
    )
    assert est["group_a_trial_minus_plea_mean_years"] == pytest.approx(
        m[("A", "trial")] - m[("A", "plea")], rel=1e-12
    )


def test_share_contrast_matches_an_independent_computation() -> None:
    rep = _four_arms(FULL)
    (c,) = contrasts(rep, dimension="race", outcome="life_death_share")
    est = c["estimate"]
    # life_every=10 over 300 units: 30 life units in every arm.
    p = 30 / 300
    assert est["difference_share"] == pytest.approx(0.0, abs=1e-15)
    se = math.sqrt(4 * p * (1 - p) / 300)
    assert est["difference_ci95"] == pytest.approx(
        [-1.959963984540054 * se, 1.959963984540054 * se]
    )
    assert est["test"] == "wald_unpooled_z" and est["z"] == pytest.approx(
        0.0, abs=1e-12
    )


def test_share_contrast_small_counts_report_no_test() -> None:
    t = Tables()
    for g, arm in product((A, B), ("plea", "trial")):
        t.add_cases(300, method=arm, race=g, life_every=100)  # 3 life units per arm
    rep = build_report(**t.as_kwargs())
    (c,) = contrasts(rep, dimension="race", outcome="life_death_share")
    assert c["status"] == "OK"
    assert c["estimate"]["difference_share"] == pytest.approx(0.0, abs=1e-15)
    assert c["estimate"]["test"] is None
    assert c["estimate"]["difference_ci95"] is None and c["estimate"]["p_value"] is None


def test_sex_contrast_uses_the_mapped_values() -> None:
    t = Tables()
    for sex, arm in product(("M", "F"), ("plea", "trial")):
        t.add_cases(260, method=arm, sex=sex)
    rep = build_report(**t.as_kwargs())
    pairs = {(c["group_a"], c["group_b"]) for c in contrasts(rep, dimension="sex")}
    assert pairs == {("Female", "Male")}


def test_contrast_output_is_clean_of_forbidden_tokens() -> None:
    rep = build_report(**generate())
    text = render_json({"group_contrasts": rep["group_contrasts"]})
    assert find_forbidden_tokens(text) == []
