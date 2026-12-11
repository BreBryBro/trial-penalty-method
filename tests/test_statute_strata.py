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


# A known offense date on or after the first boundary contradicts the
# sentence-date fallback (an offense cannot follow its own sentence), whether or
# not every other charge has a date (METHOD.md section 7).
@pytest.mark.parametrize(
    "offense_dates",
    [
        [date(2025, 6, 1), date(2026, 2, 1)],  # every date known, versions differ
        [None, date(2026, 3, 1)],  # one date missing, the known one is later
        [None, date(2026, 1, 1)],  # a known date exactly on the boundary
    ],
)
def test_a_known_offense_date_on_or_after_the_boundary_blocks_the_fallback(
    offense_dates: list[date | None],
) -> None:
    assert resolve_statute_version(offense_dates, date(2025, 12, 1), B) == (
        None,
        "dates_conflict",
    )


def test_the_fallback_still_applies_when_no_known_date_contradicts_it() -> None:
    assert resolve_statute_version([None, date(2025, 3, 1)], date(2025, 12, 1), B) == (
        0,
        "sentence_date",
    )
    assert resolve_statute_version([None, None], date(2025, 12, 1), B) == (
        0,
        "sentence_date",
    )


def test_the_fallback_conflict_uses_the_first_boundary_of_several() -> None:
    two = parse_boundaries(["2026-01-01", "2027-07-01"])
    assert resolve_statute_version(
        [None, date(2026, 6, 1)], date(2025, 12, 1), two
    ) == (None, "dates_conflict")
    assert resolve_statute_version(
        [None, date(2025, 6, 1)], date(2025, 12, 1), two
    ) == (0, "sentence_date")


def test_a_partly_dated_contradicting_case_is_excluded_and_counted() -> None:
    charges = [
        {
            "county": C,
            "case_number": "SYN-1",
            "offense_date": None,
            "disposition_method_class": "plea",
        },
        {
            "county": C,
            "case_number": "SYN-1",
            "offense_date": "2026-02-01",
            "disposition_method_class": "plea",
        },
    ]
    line = {
        "county": C,
        "case_number": "SYN-1",
        "doc_number": "SYN1",
        "statute": "SYN-STATUTE-1",
        "sentence_date": "2025-12-01",
        "incarcerated_term_years": 4.0,
        "is_life": False,
        "is_death": False,
        "is_lwop": False,
    }
    built = build_cases(charges, [line])
    cov = built.coverage
    assert cov["sentence_lines_dates_conflict"] == 1
    assert cov["sentence_lines_version_from_sentence_date"] == 0
    assert cov["sentence_lines_in_analysis"] == 0
    assert built.units == ()


# The offense-date summary is computed once per case, not once per line, and
# the per-case path gives the same result as the per-line function.
def test_offense_dates_are_summarized_once_per_case(monkeypatch) -> None:
    import trial_penalty_method.cases as cases_mod

    calls: list[int] = []
    real = cases_mod.summarize_offense_dates

    def counting(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(cases_mod, "summarize_offense_dates", counting)
    charges = [
        {
            "county": C,
            "case_number": "SYN-1",
            "offense_date": "2021-01-01",
            "disposition_method_class": "plea",
        }
    ]
    line = {
        "county": C,
        "case_number": "SYN-1",
        "doc_number": "SYN1",
        "statute": "SYN-STATUTE-1",
        "sentence_date": "2022-01-01",
        "incarcerated_term_years": 4.0,
        "is_life": False,
        "is_death": False,
        "is_lwop": False,
    }
    built = build_cases(charges, [dict(line) for _ in range(50)])
    assert built.coverage["sentence_lines_in_analysis"] == 50
    assert len(calls) == 1


def test_per_case_summary_matches_the_per_line_rule_on_random_cases() -> None:
    import random

    rng = random.Random(20261211)
    pool = [
        None,
        "2025-03-01",
        "2025-12-31",
        "2026-01-01",
        "2026-02-01",
        "2027-08-01",
    ]
    for boundaries in (("2026-01-01",), ("2026-01-01", "2027-07-01")):
        bounds = parse_boundaries(boundaries)
        labels = version_labels(bounds)
        charges, lines = [], []
        expected_basis = {
            "offense_dates": 0,
            "sentence_date": 0,
            "unknown": 0,
            "dates_conflict": 0,
        }
        expected_units: set[tuple[str, str]] = set()
        for n in range(400):
            case = f"SYN-{n}"
            dates = [rng.choice(pool) for _ in range(rng.randint(1, 4))]
            for d in dates:
                charges.append(
                    {
                        "county": C,
                        "case_number": case,
                        "offense_date": d,
                        "disposition_method_class": "plea",
                    }
                )
            parsed = [None if d is None else date.fromisoformat(d) for d in dates]
            for _ in range(rng.randint(1, 3)):
                sd = rng.choice(pool)
                lines.append(
                    {
                        "county": C,
                        "case_number": case,
                        "doc_number": "SYN1",
                        "statute": "SYN-STATUTE-1",
                        "sentence_date": sd,
                        "incarcerated_term_years": 4.0,
                        "is_life": False,
                        "is_death": False,
                        "is_lwop": False,
                    }
                )
                idx, basis = resolve_statute_version(
                    parsed, None if sd is None else date.fromisoformat(sd), bounds
                )
                expected_basis[basis] += 1
                if idx is not None:
                    expected_units.add((case, labels[idx]))
        built = build_cases(charges, lines, statute_version_boundaries=boundaries)
        cov = built.coverage
        assert (
            cov["sentence_lines_version_from_offense_dates"]
            == (expected_basis["offense_dates"])
        )
        assert (
            cov["sentence_lines_version_from_sentence_date"]
            == (expected_basis["sentence_date"])
        )
        assert (
            cov["sentence_lines_statute_version_unknown"] == expected_basis["unknown"]
        )
        assert cov["sentence_lines_dates_conflict"] == expected_basis["dates_conflict"]
        assert {(u.case_number, u.statute_version) for u in built.units} == (
            expected_units
        )
        assert min(expected_basis.values()) > 0  # every basis is exercised
