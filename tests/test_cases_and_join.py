# SPDX-License-Identifier: Apache-2.0
"""Case method, case-statute units, the method map, and the demographic join with coverage and fan-out."""

from __future__ import annotations

import json

import pytest
from helpers import Tables
from trial_penalty_method import build_report
from trial_penalty_method.cases import build_cases
from trial_penalty_method.demographics import FanOutError, join_cases, resolve_people
from trial_penalty_method.taxonomy import method_class_for, unpad_doc_number

C = "SYNTHETIC COUNTY A"


def _charge(case: str, cls: str | None, offense: str | None = "2021-06-01") -> dict:
    return {
        "county": C,
        "case_number": case,
        "offense_date": offense,
        "disposition_method_class": cls,
    }


def _line(
    case: str,
    years: float | None,
    *,
    life: bool = False,
    doc: str | None = "SYN1",
    statute: str | None = "SYN-STATUTE-1",
    sentence_date: str | None = "2022-01-15",
) -> dict:
    return {
        "county": C,
        "case_number": case,
        "doc_number": doc,
        "statute": statute,
        "sentence_date": sentence_date,
        "incarcerated_term_years": years,
        "is_life": life,
        "is_death": False,
        "is_lwop": False,
    }


def test_case_is_trial_if_any_charge_is_trial() -> None:
    charges = [
        _charge("SYN-1", "plea"),
        _charge("SYN-1", "trial"),
        _charge("SYN-2", "plea"),
        _charge("SYN-2", "judicial"),
        _charge("SYN-3", "prosecutor_initiated"),
        _charge("SYN-4", None),
    ]
    lines = [_line(f"SYN-{i}", 3.0) for i in range(1, 5)]
    built = build_cases(charges, lines)
    by_case = {c.case_number: c.method for c in built.cases}
    assert by_case == {"SYN-1": "trial", "SYN-2": "plea"}
    assert built.coverage["cases_excluded_no_plea_or_trial"] == 1
    assert built.coverage["charge_rows_without_method_class"] == 1
    assert built.coverage["sentence_lines_of_cases_without_plea_or_trial"] == 2
    assert {u.method for u in built.units if u.case_number == "SYN-1"} == {"trial"}


def test_raw_method_strings_use_the_pre_registered_map() -> None:
    assert method_class_for("Jury Trial") == "trial"
    assert method_class_for("NON-JURY TRIAL") == "trial"
    assert method_class_for("  guilty   plea ") == "plea"
    assert method_class_for("Dismissed- Request of the State") == "prosecutor_initiated"
    assert method_class_for("A string no catalog has seen") == "other"
    assert method_class_for("") is None and method_class_for(None) is None


def test_explicit_null_method_class_is_not_derived_from_the_raw_string() -> None:
    # null = no method recorded; the raw string is read only when the class key
    # is absent (schema/charge_disposition.schema.json, DATA-DICTIONARY.md).
    null_class = {
        **_charge("SYN-1", None),
        "disposition_method": "Jury Trial",
    }
    built = build_cases(
        [null_class, _charge("SYN-1", "plea")], [_line("SYN-1", 3.0)]
    )
    assert [c.method for c in built.cases] == ["plea"]
    assert built.coverage["charge_rows_without_method_class"] == 1

    absent_class = {
        k: v for k, v in null_class.items() if k != "disposition_method_class"
    }
    built = build_cases(
        [absent_class, _charge("SYN-1", "plea")], [_line("SYN-1", 3.0)]
    )
    assert [c.method for c in built.cases] == ["trial"]
    assert built.coverage["charge_rows_without_method_class"] == 0


def test_terms_outside_the_open_interval_never_count_as_finite() -> None:
    charges = [_charge("SYN-1", "plea"), _charge("SYN-2", "plea")]
    lines = [
        _line("SYN-1", 0.0),  # not in (0, 200)
        _line("SYN-1", 250.0),  # not in (0, 200)
        _line("SYN-2", 0.0),
        _line("SYN-2", 7.0),
    ]
    built = build_cases(charges, lines)
    by_case = {u.case_number: u.finite_years for u in built.units}
    assert by_case == {"SYN-1": None, "SYN-2": 7.0}
    assert built.coverage["cases_in_analysis"] == 2


def test_an_integer_term_too_large_for_a_float_is_out_of_range() -> None:
    # A JSON integer such as 10**309 parses to a Python int that float() cannot
    # convert. It lies outside (0, 200), so it is not a finite term, like 1e309.
    huge = json.loads("1" + "0" * 309)
    assert isinstance(huge, int)
    charges = [_charge("SYN-1", "plea"), _charge("SYN-2", "plea")]
    lines = [_line("SYN-1", huge), _line("SYN-2", -huge), _line("SYN-2", 7.0)]
    built = build_cases(charges, lines)
    by_case = {u.case_number: u.finite_years for u in built.units}
    assert by_case == {"SYN-1": None, "SYN-2": 7.0}


def test_case_without_sentence_lines_is_excluded_and_counted() -> None:
    built = build_cases([_charge("SYN-1", "trial")], [])
    assert built.cases == () and built.coverage["cases_excluded_no_sentence_lines"] == 1


def test_unpadding() -> None:
    assert unpad_doc_number("0000123") == "123"
    assert unpad_doc_number(" 00SYN12 ") == "SYN12"
    assert unpad_doc_number("000") is None and unpad_doc_number(None) is None


def test_vendor_value_is_used_and_disagreements_are_counted() -> None:
    res = resolve_people(
        [
            {
                "doc_number": "000SYN1",
                "source": "vendor",
                "race": "Synthetic Group A",
                "sex": "U",
            },
            {
                "doc_number": "SYN1",
                "source": "scrape",
                "race": "Synthetic Group B",
                "sex": "Male",
            },
            {
                "doc_number": "SYN2",
                "source": "scrape",
                "race": "Synthetic Group C",
                "sex": "Female",
            },
            {
                "doc_number": "SYN3",
                "source": "vendor",
                "race": "Synthetic Group A",
                "sex": "M",
            },
            {
                "doc_number": "SYN3",
                "source": "scrape",
                "race": "Synthetic Group A",
                "sex": "Male",
            },
        ]
    )
    p1 = res.people["SYN1"]
    assert (p1.race, p1.sex, p1.source) == (
        "Synthetic Group A",
        "unknown",
        "vendor",
    )  # vendor U not filled
    assert res.people["SYN2"].source == "scrape"  # not in the extract: scrape only
    assert res.disagreements == {"race": 1, "sex": 1}
    assert res.people_in_both_sources == 2


def test_duplicate_doc_within_a_source_is_fan_out() -> None:
    with pytest.raises(FanOutError):
        resolve_people(
            [
                {
                    "doc_number": "SYN1",
                    "source": "vendor",
                    "race": "Synthetic Group A",
                    "sex": "M",
                },
                {
                    "doc_number": "0SYN1",
                    "source": "vendor",
                    "race": "Synthetic Group A",
                    "sex": "M",
                },
            ]
        )


def test_case_with_two_people_is_fan_out_and_fails_the_build() -> None:
    built = build_cases(
        [_charge("SYN-1", "plea")],
        [_line("SYN-1", 3.0, doc="SYN1"), _line("SYN-1", 4.0, doc="SYN2")],
    )
    res = resolve_people(
        [
            {
                "doc_number": "SYN1",
                "source": "vendor",
                "race": "Synthetic Group A",
                "sex": "M",
            },
            {
                "doc_number": "SYN2",
                "source": "vendor",
                "race": "Synthetic Group B",
                "sex": "F",
            },
        ]
    )
    with pytest.raises(FanOutError):
        join_cases(built.cases, res)


def test_join_coverage_is_reported() -> None:
    t = Tables()
    t.add_cases(6, method="plea")
    t.add_cases(3, method="plea", source="scrape", sex="Female")
    t.add_cases(1, method="plea", with_person=False)
    rep = build_report(**t.as_kwargs())
    j = rep["coverage"]["demographic_join"]
    assert j["candidate_cases"] == 10 and j["matched_cases"] == 9
    assert j["matched_cases_by_source"] == {"vendor": 6, "scrape": 3}
    assert j["join_coverage"] == pytest.approx(0.9)
    assert j["fanout_ratio"] == 1.0 and j["fanout_cases_excluded"] == 0


def _person(doc: str, source: str = "vendor") -> dict:
    return {
        "doc_number": doc,
        "source": source,
        "race": "Synthetic Group A",
        "sex": "M",
    }


def test_case_with_two_doc_numbers_is_fan_out_even_when_neither_matches() -> None:
    built = build_cases(
        [_charge("SYN-1", "plea")],
        [_line("SYN-1", 3.0, doc="SYN1"), _line("SYN-1", 4.0, doc="SYN2")],
    )
    res = resolve_people([_person("SYN9")])
    with pytest.raises(FanOutError):
        join_cases(built.cases, res)
    # Above the default bound the case is excluded as fan-out, never placed in
    # demographic_unknown.
    j = join_cases(built.cases, res, max_fanout_ratio=2.0)
    assert j.joined == ()
    assert j.coverage["fanout_cases_excluded"] == 1
    assert j.coverage["cases_unmatched"] == 0
    assert j.coverage["demographic_unknown_cases"] == 0


def test_case_with_one_unmatched_doc_number_stays_demographic_unknown() -> None:
    built = build_cases([_charge("SYN-1", "plea")], [_line("SYN-1", 3.0, doc="SYN1")])
    j = join_cases(built.cases, resolve_people([_person("SYN9")]))
    assert [(jc.race, jc.sex, jc.source) for jc in j.joined] == [
        ("demographic_unknown", "demographic_unknown", None)
    ]
    assert j.coverage["cases_unmatched"] == 1
    assert j.coverage["fanout_cases_excluded"] == 0


@pytest.mark.parametrize("bound", [float("nan"), float("inf"), float("-inf"), 0.5, 0.0])
def test_fanout_bound_must_be_finite_and_at_least_one(bound: float) -> None:
    built = build_cases([_charge("SYN-1", "plea")], [_line("SYN-1", 3.0, doc="SYN1")])
    res = resolve_people([_person("SYN9")])
    with pytest.raises(ValueError, match="max_fanout_ratio") as err:
        join_cases(built.cases, res, max_fanout_ratio=bound)
    assert not isinstance(err.value, FanOutError)
    # build_report refuses the bound before it reads any input row: this charge
    # row would otherwise fail on its blank county.
    blank_county = [
        {"county": " ", "case_number": "SYN-1", "disposition_method_class": "plea"}
    ]
    with pytest.raises(ValueError, match="max_fanout_ratio"):
        build_report(blank_county, [], [], max_fanout_ratio=bound)


def test_report_json_refuses_non_finite_numbers() -> None:
    from trial_penalty_method import render_json

    for value in (float("nan"), float("inf")):
        with pytest.raises(ValueError):
            render_json({"coverage": {"max_fanout_ratio": value}})


def test_join_coverage_counts_only_cases_that_receive_demographics() -> None:
    # Above the default bound: one fan-out case with both DOC numbers matched,
    # one matched case, one unmatched case.
    built = build_cases(
        [_charge("SYN-1", "plea"), _charge("SYN-2", "plea"), _charge("SYN-3", "trial")],
        [
            _line("SYN-1", 3.0, doc="SYN1"),
            _line("SYN-1", 4.0, doc="SYN2"),
            _line("SYN-2", 5.0, doc="SYN3"),
            _line("SYN-3", 6.0, doc="SYN4"),
        ],
    )
    res = resolve_people([_person("SYN1"), _person("SYN2"), _person("SYN3")])
    j = join_cases(built.cases, res, max_fanout_ratio=2.0)
    c = j.coverage
    assert len(j.joined) == 2
    assert c["matched_cases"] == 1
    assert c["matched_cases_by_source"] == {"vendor": 1, "scrape": 0}
    assert c["matched_cases"] == sum(c["matched_cases_by_source"].values())
    assert c["join_coverage"] == pytest.approx(1 / 3)
    assert c["fanout_cases_excluded"] == 1 and c["cases_unmatched"] == 1
    assert c["candidate_cases"] == (
        c["matched_cases"] + c["demographic_unknown_cases"] + c["fanout_cases_excluded"]
    )
    # The ratio still counts every matched person row against every case with a
    # match: (2 + 1) / 2.
    assert c["fanout_ratio"] == pytest.approx(1.5)
