# SPDX-License-Identifier: Apache-2.0
"""Published categories verbatim, the explicit unknown bucket, demographic_unknown, group sizes."""

from __future__ import annotations

import pytest
from helpers import Tables, cells
from trial_penalty_method import build_report
from trial_penalty_method.demographics import resolve_people
from trial_penalty_method.fixture import generate
from trial_penalty_method.taxonomy import normalize_race, normalize_sex


@pytest.mark.parametrize("raw", [None, "", "   ", "Not Reported", "not reported"])
def test_race_unknown_tokens(raw: str | None) -> None:
    assert normalize_race(raw) == "unknown"


@pytest.mark.parametrize(
    "raw",
    [
        "Synthetic Group A",
        "Two or more races (not of Hispanic origin)",
        "Hispanic or Latino",
    ],
)
def test_race_is_passed_through_verbatim(raw: str) -> None:
    assert normalize_race(raw) == raw
    assert normalize_race(f"  {raw} ") == raw


def test_race_value_colliding_with_a_bucket_name_is_refused() -> None:
    with pytest.raises(ValueError):
        normalize_race("demographic_unknown")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("M", "Male"),
        ("Male", "Male"),
        ("F", "Female"),
        ("Female", "Female"),
        ("U", "unknown"),
        (None, "unknown"),
        ("", "unknown"),
    ],
)
def test_sex_map_is_pre_registered(raw: str | None, expected: str) -> None:
    assert normalize_sex(raw) == expected


@pytest.mark.parametrize("raw", ["X", "Unknown", "Other", "1"])
def test_unmapped_sex_code_is_refused_not_guessed(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_sex(raw)


def test_unknown_and_demographic_unknown_are_their_own_groups() -> None:
    t = Tables()
    t.add_cases(260, method="plea", race="Synthetic Group A")
    t.add_cases(260, method="trial", race="Synthetic Group A")
    t.add_cases(7, method="plea", race="Not Reported", sex="U")
    t.add_cases(3, method="trial", race=None, sex="U")
    t.add_cases(4, method="plea", with_person=False)  # DOC number matches nobody
    t.add_cases(2, method="trial", with_doc=False)  # no DOC number at all
    rep = build_report(**t.as_kwargs())

    sizes = cells(rep, dimension="race", group="Synthetic Group A")[0]["group_sizes"]
    assert sizes["unknown"] == {"plea": 7, "trial": 3}
    assert sizes["demographic_unknown"] == {"plea": 4, "trial": 2}
    assert list(sizes) == ["Synthetic Group A", "unknown", "demographic_unknown"]

    unk = cells(rep, dimension="race", group="unknown")
    assert unk and all(c["status"] == "INCONCLUSIVE" for c in unk)
    dem = cells(rep, dimension="sex", group="demographic_unknown")
    assert (
        dem
        and dem[0]["arms"]["plea"]["n_units"] == 4
        and dem[0]["arms"]["trial"]["n_units"] == 2
    )
    assert rep["coverage"]["demographic_join"]["demographic_unknown_cases"] == 6


def test_unknown_buckets_listed_even_when_empty() -> None:
    t = Tables()
    t.add_cases(3, method="plea")
    t.add_cases(3, method="trial")
    rep = build_report(**t.as_kwargs())
    for c in cells(rep, dimension="race") + cells(rep, dimension="sex"):
        assert c["group_sizes"]["unknown"] == {"plea": 0, "trial": 0}
        assert c["group_sizes"]["demographic_unknown"] == {"plea": 0, "trial": 0}
    # An empty bucket is listed in group_sizes but has no cell of its own.
    assert {c["group"] for c in cells(rep, dimension="race")} == {"Synthetic Group A"}
    assert {c["group"] for c in cells(rep, dimension="sex")} == {"Male"}


def test_source_disagreements_compare_normalized_values() -> None:
    def person(source: str, race: str, sex: str) -> dict:
        return {"doc_number": "SYN1", "source": source, "race": race, "sex": sex}

    same = resolve_people(
        [
            person("vendor", "Synthetic Group A", "M"),
            person("scrape", "Synthetic Group A", "Male"),
        ]
    )
    assert same.disagreements == {"race": 0, "sex": 0}
    differ = resolve_people(
        [
            person("vendor", "Synthetic Group A", "M"),
            person("scrape", "Synthetic Group B", "Female"),
        ]
    )
    assert differ.disagreements == {"race": 1, "sex": 1}


def test_every_cell_carries_group_sizes_consistent_with_its_arms() -> None:
    rep = build_report(**generate())
    assert rep["cells"]
    for c in rep["cells"]:
        sizes = c["group_sizes"]
        assert c["group"] in sizes
        assert sizes[c["group"]]["plea"] == c["arms"]["plea"]["n_units"]
        assert sizes[c["group"]]["trial"] == c["arms"]["trial"]["n_units"]
        if c["dimension"] != "all":
            assert "unknown" in sizes and "demographic_unknown" in sizes


def test_group_sizes_sum_to_the_stratum_total() -> None:
    rep = build_report(**generate())
    for c in rep["cells"]:
        if c["dimension"] == "all":
            continue
        (base,) = cells(
            rep,
            county=c["county"],
            statute=c["statute"],
            statute_version=c["statute_version"],
            dimension="all",
            outcome=c["outcome"],
        )
        for arm in ("plea", "trial"):
            assert (
                sum(g[arm] for g in c["group_sizes"].values())
                == base["arms"][arm]["n_units"]
            )
