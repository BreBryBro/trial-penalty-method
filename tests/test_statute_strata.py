# SPDX-License-Identifier: Apache-2.0
"""Statute strata and statute versions (METHOD.md section 7)."""

from __future__ import annotations

from datetime import date

import pytest
from helpers import Tables, cells
from trial_penalty_method import build_report
from trial_penalty_method.cases import (
    build_cases,
    parse_boundaries,
    resolve_statute_version,
    version_labels,
)
from trial_penalty_method.taxonomy import normalize_statute

C = "SYNTHETIC COUNTY A"
B = (date(2026, 1, 1),)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("21-701.8[LEO]", "21-701.8"),
        ("63-2-415[1]", "63-2-415"),
        ("21-645(B)(2)", "21-645"),
        ("  21-1287 (A) ", "21-1287"),
        ("21 701.8", "21-701.8"),
        ("SYN-STATUTE-1", "SYN-STATUTE-1"),
        ("SYN   STATUTE  1", "SYN STATUTE 1"),
        ("", None),
        ("   ", None),
        ("(A)", None),
        (None, None),
    ],
)
def test_statute_normalization(raw: str | None, expected: str | None) -> None:
    assert normalize_statute(raw) == expected


def test_version_from_offense_dates_when_every_charge_has_one() -> None:
    before = [date(2025, 6, 1), date(2025, 12, 31)]
    after = [date(2026, 1, 1), date(2026, 3, 1)]
    assert resolve_statute_version(before, date(2027, 1, 1), B) == (0, "offense_dates")
    assert resolve_statute_version(after, date(2026, 9, 1), B) == (1, "offense_dates")


def test_sentence_date_before_the_boundary_settles_the_first_version() -> None:
    # A charge without an offense date: fall back to the sentence date.
    assert resolve_statute_version([None], date(2025, 12, 31), B) == (
        0,
        "sentence_date",
    )
    # Offense dates on both sides of the boundary cannot both be before a
    # pre-boundary sentence; with a later sentence the version is unknown.
    mixed = [date(2025, 6, 1), date(2026, 2, 1)]
    assert resolve_statute_version(mixed, date(2026, 6, 1), B) == (None, "unknown")


def test_version_unknown_when_dates_cannot_settle_it() -> None:
    assert resolve_statute_version([None], date(2026, 1, 1), B) == (None, "unknown")
    assert resolve_statute_version([None], None, B) == (None, "unknown")
    assert resolve_statute_version([], None, B) == (None, "unknown")


def test_offense_after_boundary_with_sentence_before_it_is_a_conflict() -> None:
    assert resolve_statute_version([date(2026, 2, 1)], date(2025, 12, 1), B) == (
        None,
        "dates_conflict",
    )


def test_version_labels_and_boundary_validation() -> None:
    assert version_labels(B) == ("before 2026-01-01", "on or after 2026-01-01")
    two = parse_boundaries(["2026-01-01", "2027-07-01"])
    assert version_labels(two) == (
        "before 2026-01-01",
        "2026-01-01 to before 2027-07-01",
        "on or after 2027-07-01",
    )
    with pytest.raises(ValueError):
        parse_boundaries([])
    with pytest.raises(ValueError):
        parse_boundaries(["2026-01-01", "2026-01-01"])


def test_excluded_lines_are_counted() -> None:
    charges = [
        {
            "county": C,
            "case_number": "SYN-1",
            "offense_date": "2021-01-01",
            "disposition_method_class": "plea",
        },
        {
            "county": C,
            "case_number": "SYN-2",
            "offense_date": None,
            "disposition_method_class": "plea",
        },
        {
            "county": C,
            "case_number": "SYN-3",
            "offense_date": "2026-02-01",
            "disposition_method_class": "plea",
        },
    ]

    def line(case: str, statute: str | None, sentenced: str | None) -> dict:
        return {
            "county": C,
            "case_number": case,
            "doc_number": "SYN1",
            "statute": statute,
            "sentence_date": sentenced,
            "incarcerated_term_years": 4.0,
            "is_life": False,
            "is_death": False,
            "is_lwop": False,
        }

    built = build_cases(
        charges,
        [
            line("SYN-1", None, "2022-01-01"),  # no statute
            line("SYN-1", "SYN-STATUTE-1", "2022-01-01"),  # offense date settles it
            line("SYN-2", "SYN-STATUTE-1", "2026-03-01"),  # unknown
            line("SYN-2", "SYN-STATUTE-1", "2025-11-01"),  # sentence date settles it
            line("SYN-3", "SYN-STATUTE-1", "2025-12-01"),  # conflict
        ],
    )
    cov = built.coverage
    assert cov["sentence_lines"] == 5
    assert cov["sentence_lines_without_statute"] == 1
    assert cov["sentence_lines_version_from_offense_dates"] == 1
    assert cov["sentence_lines_version_from_sentence_date"] == 1
    assert cov["sentence_lines_statute_version_unknown"] == 1
    assert cov["sentence_lines_dates_conflict"] == 1
    assert cov["sentence_lines_in_analysis"] == 2
    assert cov["cases_excluded_no_line_in_a_stratum"] == 1  # SYN-3
    assert built.county_coverage[C] == {
        "sentence_lines_of_plea_or_trial_cases": 5,
        "sentence_lines_in_a_stratum": 2,
    }


def test_a_statute_is_split_by_version_and_never_pooled_across_versions() -> None:
    t = Tables()
    t.add_cases(
        260, method="plea", offense_date="2025-05-01", sentence_date="2025-09-01"
    )
    t.add_cases(
        260,
        method="trial",
        offense_date="2025-05-01",
        sentence_date="2025-09-01",
        years=8.0,
    )
    t.add_cases(
        260, method="plea", offense_date="2026-01-05", sentence_date="2026-06-01"
    )
    t.add_cases(
        10, method="trial", offense_date="2026-01-05", sentence_date="2026-06-01"
    )
    rep = build_report(**t.as_kwargs())
    before = cells(rep, dimension="all", statute_version="before 2026-01-01")
    after = cells(rep, dimension="all", statute_version="on or after 2026-01-01")
    assert {c["status"] for c in before} == {"OK"}
    assert {c["status"] for c in after} == {"INCONCLUSIVE"}
    assert {c["arms"]["trial"]["n_units"] for c in after} == {10}
    assert {(c["statute"], c["statute_version"]) for c in rep["cells"]} == {
        ("SYN-STATUTE-1", "before 2026-01-01"),
        ("SYN-STATUTE-1", "on or after 2026-01-01"),
    }


def test_one_case_can_contribute_lines_to_two_statutes() -> None:
    charges = [
        {
            "county": C,
            "case_number": "SYN-1",
            "offense_date": "2021-01-01",
            "disposition_method_class": "trial",
        }
    ]
    base = {
        "county": C,
        "case_number": "SYN-1",
        "doc_number": "SYN1",
        "sentence_date": "2022-01-01",
        "incarcerated_term_years": 4.0,
        "is_life": False,
        "is_death": False,
        "is_lwop": False,
    }
    built = build_cases(
        charges,
        [
            {**base, "statute": "SYN-STATUTE-1"},
            {**base, "statute": "SYN-STATUTE-2 (B)"},
        ],
    )
    assert sorted(u.statute for u in built.units) == [
        "SYN-STATUTE-1",
        "SYN-STATUTE-2",
    ]
    assert len(built.cases) == 1


def test_arms_report_units_and_the_lines_collapsed_into_them() -> None:
    t = Tables()
    t.add_cases(3, method="plea")
    # A second line, same statute, on the first plea case.
    extra = dict(t.sentence_lines[0])
    t.sentence_lines.append(extra)
    rep = build_report(**t.as_kwargs())
    (cell,) = cells(rep, dimension="all", outcome="life_death_share")
    assert cell["arms"]["plea"]["n_units"] == 3
    assert cell["arms"]["plea"]["n_lines"] == 4
