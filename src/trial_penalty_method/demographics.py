# SPDX-License-Identifier: Apache-2.0
"""Resolve each person's published race and sex, then join cases to people.

Rules (METHOD.md sections 4 and 5):

- Two sources: ``vendor`` (ODOC's public vendor extract) and ``scrape`` (the
  ODOC public offender lookup pages). The vendor value is used for a person in the
  vendor extract; the scrape value is used only for a person the extract lacks.
- A person present in both whose normalized values differ is counted per
  dimension and reported. The vendor value is still the one used; no per-person
  choice is made, and a vendor ``unknown`` is never filled from the scrape.
- The join key is the DOC number with leading zeros stripped.
- A case with no DOC number, or whose DOC number matches no person, goes to the
  explicit ``demographic_unknown`` cohort; it is never imputed.
- Fan-out check: more than one row for the same DOC number within one source, or
  a case carrying more than one DOC number, is fan-out. The build fails when the
  measured ratio exceeds the configured bound (default 1.0, i.e. none allowed).
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .cases import CaseRecord
from .taxonomy import (
    DEMOGRAPHIC_UNKNOWN,
    normalize_race,
    normalize_sex,
    unpad_doc_number,
)

SOURCES = ("vendor", "scrape")
DEFAULT_MAX_FANOUT_RATIO = 1.0


class FanOutError(ValueError):
    """The join produced more matches than candidates allow; no number may be trusted."""


def check_max_fanout_ratio(bound: float) -> None:
    """Refuse a fan-out bound that is not a finite number of at least 1.0."""
    if not (math.isfinite(bound) and bound >= 1.0):
        raise ValueError(
            f"max_fanout_ratio must be a finite number of at least 1.0; got {bound!r}"
        )


@dataclass(frozen=True, slots=True)
class PersonDemographics:
    race: str
    sex: str
    source: str  # "vendor" | "scrape"


@dataclass(frozen=True, slots=True)
class Resolution:
    people: dict[str, PersonDemographics]
    disagreements: dict[
        str, int
    ]  # per dimension: people in both sources whose values differ
    people_in_both_sources: int


def resolve_people(rows: Iterable[Mapping[str, Any]]) -> Resolution:
    by_source: dict[str, dict[str, PersonDemographics]] = {s: {} for s in SOURCES}
    for row in rows:
        source = row.get("source")
        if source not in SOURCES:
            raise ValueError(f"source must be one of {SOURCES}; got {source!r}")
        doc = unpad_doc_number(row.get("doc_number"))
        if doc is None:
            raise ValueError("person_demographics row without a DOC number")
        if doc in by_source[source]:
            raise FanOutError(f"duplicate DOC number within source {source!r}")
        by_source[source][doc] = PersonDemographics(
            race=normalize_race(row.get("race")),
            sex=normalize_sex(row.get("sex")),
            source=source,
        )

    vendor, scrape = by_source["vendor"], by_source["scrape"]
    people: dict[str, PersonDemographics] = dict(vendor)
    for doc, p in scrape.items():
        if doc not in people:
            people[doc] = p

    both = sorted(set(vendor) & set(scrape))
    disagreements = {
        "race": sum(1 for d in both if vendor[d].race != scrape[d].race),
        "sex": sum(1 for d in both if vendor[d].sex != scrape[d].sex),
    }
    return Resolution(
        people=people, disagreements=disagreements, people_in_both_sources=len(both)
    )


@dataclass(frozen=True, slots=True)
class JoinedCase:
    case: CaseRecord
    race: str  # published value, "unknown", or "demographic_unknown"
    sex: str
    source: str | None  # "vendor" | "scrape" | None when unmatched


@dataclass(frozen=True, slots=True)
class JoinResult:
    joined: tuple[JoinedCase, ...]
    coverage: dict[str, Any]


def join_cases(
    cases: Sequence[CaseRecord],
    resolution: Resolution,
    *,
    max_fanout_ratio: float = DEFAULT_MAX_FANOUT_RATIO,
) -> JoinResult:
    check_max_fanout_ratio(max_fanout_ratio)
    joined: list[JoinedCase] = []
    candidates = len(cases)
    matched_cases = 0  # cases assigned a person's demographics
    cases_with_a_match = 0  # cases with at least one matched person, fan-out included
    match_rows = 0
    no_doc = 0
    unmatched = 0
    fanout_cases = 0
    by_source = {s: 0 for s in SOURCES}
    for case in cases:
        if not case.doc_numbers:
            no_doc += 1
            joined.append(
                JoinedCase(case, DEMOGRAPHIC_UNKNOWN, DEMOGRAPHIC_UNKNOWN, None)
            )
            continue
        hits = [
            resolution.people[d] for d in case.doc_numbers if d in resolution.people
        ]
        if hits:
            cases_with_a_match += 1
            match_rows += len(hits)
        if len(case.doc_numbers) > 1:
            fanout_cases += 1
            continue  # fan-out whether or not any DOC number matched; counted below
        if not hits:
            unmatched += 1
            joined.append(
                JoinedCase(case, DEMOGRAPHIC_UNKNOWN, DEMOGRAPHIC_UNKNOWN, None)
            )
            continue
        p = hits[0]
        matched_cases += 1
        by_source[p.source] += 1
        joined.append(JoinedCase(case, p.race, p.sex, p.source))

    ratio = (match_rows / cases_with_a_match) if cases_with_a_match else 0.0
    coverage = {
        "candidate_cases": candidates,
        "matched_cases": matched_cases,
        "matched_cases_by_source": by_source,
        "cases_without_doc_number": no_doc,
        "cases_unmatched": unmatched,
        "demographic_unknown_cases": no_doc + unmatched,
        "fanout_cases_excluded": fanout_cases,
        "fanout_ratio": ratio,
        "max_fanout_ratio": max_fanout_ratio,
        "join_coverage": (matched_cases / candidates) if candidates else 0.0,
        "people_in_both_sources": resolution.people_in_both_sources,
        "source_disagreements": dict(resolution.disagreements),
    }
    if ratio > max_fanout_ratio or (fanout_cases and max_fanout_ratio <= 1.0):
        raise FanOutError(
            f"fan-out ratio {ratio:.4f} exceeds bound {max_fanout_ratio}; {fanout_cases} case(s) fan out"
        )
    return JoinResult(joined=tuple(joined), coverage=coverage)
