# SPDX-License-Identifier: Apache-2.0
"""The unit of analysis: one observation per case per statute (METHOD.md section 3)."""

from __future__ import annotations

import pytest
from helpers import Tables, cells
from trial_penalty_method import build_report
from trial_penalty_method.cases import build_cases, collapse_lines

C = "SYNTHETIC COUNTY A"


def _charge(case: str, cls: str = "plea") -> dict:
    return {
        "county": C,
        "case_number": case,
        "offense_date": "2021-06-01",
        "disposition_method_class": cls,
    }


def _line(
    case: str,
    years: float | None,
    *,
    statute: str = "SYN-STATUTE-1",
    life: bool = False,
    lwop: bool = False,
) -> dict:
    return {
        "county": C,
        "case_number": case,
        "doc_number": "SYN1",
        "statute": statute,
        "sentence_date": "2022-01-15",
        "incarcerated_term_years": years,
        "is_life": life,
        "is_death": False,
        "is_lwop": lwop,
    }


def test_a_case_with_three_lines_on_one_statute_counts_once() -> None:
    built = build_cases(
        [_charge("SYN-1")],
        [
            _line("SYN-1", 2.0),
            _line("SYN-1", 9.0),
            _line("SYN-1 ", 5.5, statute="SYN-STATUTE-1 (A)"),
        ],
    )
    assert len(built.units) == 1
    (unit,) = built.units
    assert unit.n_lines == 3
    assert built.coverage["sentence_lines_in_analysis"] == 3
    assert built.coverage["case_statute_units_in_analysis"] == 1


def test_two_statutes_in_one_case_count_once_each() -> None:
    built = build_cases(
        [_charge("SYN-1", "trial")],
        [
            _line("SYN-1", 2.0),
            _line("SYN-1", 3.0),
            _line("SYN-1", 4.0, statute="SYN-STATUTE-2"),
        ],
    )
    assert sorted((u.statute, u.n_lines) for u in built.units) == [
        ("SYN-STATUTE-1", 2),
        ("SYN-STATUTE-2", 1),
    ]
    assert len(built.cases) == 1


def test_collapse_rule_takes_the_longest_finite_term() -> None:
    built = build_cases(
        [_charge("SYN-1")],
        [
            _line("SYN-1", 2.0),
            _line("SYN-1", 12.5),
            _line("SYN-1", 250.0),  # outside (0, 200): never the unit's term
            _line("SYN-1", None),
        ],
    )
    (unit,) = built.units
    assert unit.finite_years == 12.5 and unit.life_death is False
    assert collapse_lines([3.0, None, 8.0], [False, False, False]) == (8.0, False)
    assert collapse_lines([None, None], [False, False]) == (None, False)


@pytest.mark.parametrize("flag", ["life", "lwop"])
def test_life_or_death_on_any_line_makes_the_unit_life_death(flag: str) -> None:
    built = build_cases(
        [_charge("SYN-1")],
        [_line("SYN-1", 20.0), _line("SYN-1", None, **{flag: True})],
    )
    (unit,) = built.units
    assert unit.life_death is True
    assert unit.finite_years is None  # a life/death unit has no finite term
    assert collapse_lines([20.0, None], [False, True]) == (None, True)


def test_floor_counts_units_not_lines() -> None:
    # 249 trial cases, each with 3 lines on the same statute: 747 lines, 249 units.
    t = Tables()
    t.add_cases(300, method="plea")
    t.add_cases(249, method="trial", years=9.0)
    trial_lines = [
        ln for ln in t.sentence_lines if ln["incarcerated_term_years"] >= 9.0
    ]
    t.sentence_lines.extend(dict(ln) for ln in trial_lines for _ in range(2))
    rep = build_report(**t.as_kwargs())
    all_cells = cells(rep, dimension="all")
    assert sorted(c["outcome"] for c in all_cells) == [
        "finite_sentence_years",
        "life_death_share",
    ]
    for c in all_cells:
        assert c["arms"]["trial"]["n_units"] == 249
        assert c["arms"]["trial"]["n_lines"] == 747
        assert c["status"] == "INCONCLUSIVE" and c["estimate"] is None


def test_floor_is_met_at_250_units_regardless_of_lines() -> None:
    t = Tables()
    t.add_cases(250, method="plea")
    t.add_cases(250, method="trial", years=8.0)
    rep = build_report(**t.as_kwargs())
    assert {c["status"] for c in cells(rep, dimension="all")} == {"OK"}
    assert rep["unit_of_analysis"] == "case_statute"


def test_a_case_gives_at_most_one_unit_per_stratum() -> None:
    # The unit and the stratum are both keyed on statute and statute version, so
    # one case never contributes two units to the same comparison.
    t = Tables()
    t.add_cases(40, method="plea")
    t.add_cases(40, method="trial", years=6.0)
    t.sentence_lines.extend(dict(ln) for ln in list(t.sentence_lines) for _ in range(3))
    built = build_cases(t.charge_dispositions, t.sentence_lines)
    keys = [
        (u.county, u.statute, u.statute_version, u.case_number) for u in built.units
    ]
    assert len(keys) == len(set(keys)) == 80
