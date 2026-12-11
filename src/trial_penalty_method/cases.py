# SPDX-License-Identifier: Apache-2.0
"""Build the analysis records from charge dispositions and sentence lines.

Rules (METHOD.md sections 3 and 7):

- Only charges with a recorded method class are read for the case's method.
- A case is ``trial`` if ANY of its charges has class ``trial``; otherwise it is
  ``plea`` if any charge has class ``plea``. A case whose charges carry only
  other classes (prosecutor_initiated, judicial, other) is excluded and counted.
- Each sentence line of a plea or trial case is placed in the stratum
  county x statute x statute version. A line with no statute, or whose statute
  version cannot be settled from the dates, is excluded and counted. A case
  with no sentence line is excluded and counted.
- The unit of analysis is the case-statute: all lines of one case that share a
  statute and statute version collapse into one unit, which takes the case's
  method. A case with lines on two statutes gives two units.
- Collapse rule: the unit is ``life_death`` if ANY of its lines is flagged life,
  death or LWOP. A unit that is not life/death has as its finite term the
  LONGEST line term strictly between 0 and 200 years (None if no line has one).
  A life/death unit has no finite term.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from .taxonomy import (
    VALID_METHOD_CLASSES,
    method_class_for,
    normalize_county,
    normalize_statute,
    unpad_doc_number,
)

TERM_MIN_EXCLUSIVE = 0.0
TERM_MAX_EXCLUSIVE = 200.0

# A statute's meaning can change on a date. Each boundary splits a statute into
# versions by offense date. Pre-registered default: one boundary, 2026-01-01, the
# effective date of Laws 2024, c. 366. Assigning versions by offense date is a
# working assumption (operator), unverified: the statute does not say how it
# reaches offenses committed earlier (METHOD.md section 7).
DEFAULT_STATUTE_VERSION_BOUNDARIES: tuple[str, ...] = ("2026-01-01",)

CaseKey = tuple[str, str]


@dataclass(frozen=True, slots=True)
class CaseRecord:
    county: str
    case_number: str
    method: str  # "plea" | "trial"
    doc_numbers: tuple[str, ...]  # unpadded, distinct, sorted


@dataclass(frozen=True, slots=True)
class UnitRecord:
    """One case-statute: the lines of one case on one statute and statute version."""

    county: str
    case_number: str
    statute: str
    statute_version: str
    method: str  # "plea" | "trial", from the case
    finite_years: (
        float | None
    )  # longest line term in (0, 200); None if life/death or none
    life_death: bool  # any line flagged life, death or LWOP
    n_lines: int  # sentence lines collapsed into this unit

    @property
    def case_key(self) -> CaseKey:
        return (self.county, self.case_number)


UnitKey = tuple[str, str, str, str]  # county, case_number, statute, statute_version


def collapse_lines(
    finite_terms: Sequence[float | None], life_death_flags: Sequence[bool]
) -> tuple[float | None, bool]:
    """Apply the collapse rule to one case-statute's lines.

    ``finite_terms`` holds each line's term when it lies strictly between 0 and
    200 years (else None). Returns (finite_years, life_death).
    """
    life_death = any(life_death_flags)
    if life_death:
        return None, True
    terms = [t for t in finite_terms if t is not None]
    return (max(terms) if terms else None), False


@dataclass(frozen=True, slots=True)
class CaseBuild:
    cases: tuple[CaseRecord, ...]
    units: tuple[UnitRecord, ...]
    coverage: dict[str, Any]
    # county -> lines of plea/trial cases, and how many of them landed in a stratum
    county_coverage: dict[str, dict[str, int]]


def _key(row: Mapping[str, Any]) -> CaseKey:
    case_number = str(row["case_number"]).strip()
    if not case_number:
        raise ValueError("case_number must be non-empty")
    return (normalize_county(str(row["county"])), case_number)


def _method_class_of(row: Mapping[str, Any]) -> str | None:
    # The raw string is read only when the class key is absent; an explicit null
    # class means no method was recorded (schema/charge_disposition.schema.json).
    if "disposition_method_class" in row:
        cls = row["disposition_method_class"]
    else:
        cls = method_class_for(row.get("disposition_method"))
    if cls is None:
        return None
    if cls not in VALID_METHOD_CLASSES:
        raise ValueError(f"disposition_method_class outside the canonical set: {cls!r}")
    return cls


def _parse_date(value: Any, field: str) -> date | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise ValueError(
            f"{field} must be an ISO date (YYYY-MM-DD); got {text!r}"
        ) from None


def parse_boundaries(boundaries: Sequence[str]) -> tuple[date, ...]:
    parsed = tuple(date.fromisoformat(b) for b in boundaries)
    if not parsed:
        raise ValueError("at least one statute version boundary is required")
    if any(b2 <= b1 for b1, b2 in zip(parsed, parsed[1:])):
        raise ValueError("statute version boundaries must be strictly increasing")
    return parsed


def version_labels(boundaries: Sequence[date]) -> tuple[str, ...]:
    """Labels of the statute versions, earliest first."""
    iso = [b.isoformat() for b in boundaries]
    labels = [f"before {iso[0]}"]
    for lo, hi in zip(iso, iso[1:]):
        labels.append(f"{lo} to before {hi}")
    labels.append(f"on or after {iso[-1]}")
    return tuple(labels)


def _interval(d: date, boundaries: Sequence[date]) -> int:
    return sum(1 for b in boundaries if b <= d)


@dataclass(frozen=True, slots=True)
class OffenseDateSummary:
    """What one case's offense dates say about its statute version.

    Computed once per case and reused for every sentence line of the case.
    """

    version: int | None  # the version every charge's date falls in, else None
    # Some known offense date is on or after the first boundary.
    known_on_or_after_first_boundary: bool


def summarize_offense_dates(
    offense_dates: Sequence[date | None], boundaries: Sequence[date]
) -> OffenseDateSummary:
    by_offense: int | None = None
    if offense_dates and all(d is not None for d in offense_dates):
        found = {_interval(d, boundaries) for d in offense_dates if d is not None}
        if len(found) == 1:
            by_offense = found.pop()
    late = any(d is not None and d >= boundaries[0] for d in offense_dates)
    return OffenseDateSummary(version=by_offense, known_on_or_after_first_boundary=late)


def _version_from_summary(
    summary: OffenseDateSummary,
    sentence_date: date | None,
    boundaries: Sequence[date],
) -> tuple[int | None, str]:
    by_offense = summary.version
    sentence_bound = sentence_date is not None and sentence_date < boundaries[0]
    if by_offense is not None:
        if sentence_bound and by_offense != 0:
            return None, "dates_conflict"
        return by_offense, "offense_dates"
    if sentence_bound:
        if summary.known_on_or_after_first_boundary:
            return None, "dates_conflict"
        return 0, "sentence_date"
    return None, "unknown"


def resolve_statute_version(
    offense_dates: Sequence[date | None],
    sentence_date: date | None,
    boundaries: Sequence[date],
) -> tuple[int | None, str]:
    """Return (version index or None, basis).

    1. If every charge of the case has an offense date and all of them fall in
       the same version, that version is used (basis ``offense_dates``).
    2. Otherwise, if the line's sentence date is before the first boundary,
       every offense in the case precedes it, so the first version is used
       (basis ``sentence_date``).
    3. Otherwise the version is unknown (basis ``unknown``).

    A case whose offense dates place it after the first boundary while the
    line's sentence date is before it contradicts itself; the version is then
    unknown (basis ``dates_conflict``). The same holds before step 2 when any
    known offense date of the case is on or after the first boundary, even if
    other charges have no offense date or fall in another version.
    """
    return _version_from_summary(
        summarize_offense_dates(offense_dates, boundaries), sentence_date, boundaries
    )


def build_cases(
    charge_dispositions: Iterable[Mapping[str, Any]],
    sentence_lines: Iterable[Mapping[str, Any]],
    *,
    statute_version_boundaries: Sequence[str] = DEFAULT_STATUTE_VERSION_BOUNDARIES,
) -> CaseBuild:
    """Return case records, line records and the counts of everything excluded."""
    boundaries = parse_boundaries(statute_version_boundaries)
    labels = version_labels(boundaries)

    n_charge_rows = 0
    n_charge_rows_no_method = 0
    has_trial: dict[CaseKey, bool] = defaultdict(bool)
    has_plea: dict[CaseKey, bool] = defaultdict(bool)
    seen_with_method: set[CaseKey] = set()
    offense_dates: dict[CaseKey, list[date | None]] = defaultdict(list)
    for row in charge_dispositions:
        n_charge_rows += 1
        key = _key(row)
        offense_dates[key].append(_parse_date(row.get("offense_date"), "offense_date"))
        cls = _method_class_of(row)
        if cls is None:
            n_charge_rows_no_method += 1
            continue
        seen_with_method.add(key)
        if cls == "trial":
            has_trial[key] = True
        elif cls == "plea":
            has_plea[key] = True

    method_of: dict[CaseKey, str] = {}
    for key in seen_with_method:
        if has_trial[key]:
            method_of[key] = "trial"
        elif has_plea[key]:
            method_of[key] = "plea"

    n_lines = 0
    n_lines_other_cases = 0
    n_no_statute = 0
    basis_counts = {
        "offense_dates": 0,
        "sentence_date": 0,
        "unknown": 0,
        "dates_conflict": 0,
    }
    cases_with_lines: set[CaseKey] = set()
    cases_in_stratum: set[CaseKey] = set()
    docs: dict[CaseKey, set[str]] = defaultdict(set)
    county_cov: dict[str, dict[str, int]] = defaultdict(
        lambda: {
            "sentence_lines_of_plea_or_trial_cases": 0,
            "sentence_lines_in_a_stratum": 0,
        }
    )
    unit_terms: dict[UnitKey, list[float | None]] = defaultdict(list)
    unit_flags: dict[UnitKey, list[bool]] = defaultdict(list)
    summaries: dict[CaseKey, OffenseDateSummary] = {}
    n_lines_in_analysis = 0
    for line in sentence_lines:
        n_lines += 1
        key = _key(line)
        doc = unpad_doc_number(line.get("doc_number"))
        if doc is not None:
            docs[key].add(doc)
        if key not in method_of:
            n_lines_other_cases += 1
            continue
        cases_with_lines.add(key)
        county_cov[key[0]]["sentence_lines_of_plea_or_trial_cases"] += 1
        sentence_date = _parse_date(line.get("sentence_date"), "sentence_date")
        statute = normalize_statute(line.get("statute"))
        if statute is None:
            n_no_statute += 1
            continue
        summary = summaries.get(key)
        if summary is None:
            summary = summaries[key] = summarize_offense_dates(
                offense_dates.get(key, []), boundaries
            )
        idx, basis = _version_from_summary(summary, sentence_date, boundaries)
        basis_counts[basis] += 1
        if idx is None:
            continue
        life_death = (
            bool(line.get("is_life"))
            or bool(line.get("is_death"))
            or bool(line.get("is_lwop"))
        )
        finite: float | None = None
        term = line.get("incarcerated_term_years")
        if term is not None:
            try:
                term = float(term)
            except OverflowError:  # an integer too large for a float: out of range
                term = None
            if term is not None and TERM_MIN_EXCLUSIVE < term < TERM_MAX_EXCLUSIVE:
                finite = term
        unit_key = (key[0], key[1], statute, labels[idx])
        unit_terms[unit_key].append(finite)
        unit_flags[unit_key].append(life_death)
        n_lines_in_analysis += 1
        cases_in_stratum.add(key)
        county_cov[key[0]]["sentence_lines_in_a_stratum"] += 1

    cases = tuple(
        CaseRecord(
            county=key[0],
            case_number=key[1],
            method=method_of[key],
            doc_numbers=tuple(sorted(docs[key])),
        )
        for key in sorted(cases_in_stratum)
    )
    units: list[UnitRecord] = []
    for unit_key in sorted(unit_terms):
        county, case_number, statute, version = unit_key
        finite_years, life_death = collapse_lines(
            unit_terms[unit_key], unit_flags[unit_key]
        )
        units.append(
            UnitRecord(
                county=county,
                case_number=case_number,
                statute=statute,
                statute_version=version,
                method=method_of[(county, case_number)],
                finite_years=finite_years,
                life_death=life_death,
                n_lines=len(unit_terms[unit_key]),
            )
        )

    coverage: dict[str, Any] = {
        "charge_rows": n_charge_rows,
        "charge_rows_without_method_class": n_charge_rows_no_method,
        "cases_with_method_class": len(seen_with_method),
        "cases_excluded_no_plea_or_trial": len(seen_with_method) - len(method_of),
        "cases_plea_or_trial": len(method_of),
        "cases_excluded_no_sentence_lines": len(method_of) - len(cases_with_lines),
        "cases_excluded_no_line_in_a_stratum": len(cases_with_lines)
        - len(cases_in_stratum),
        "cases_in_analysis": len(cases),
        "sentence_lines": n_lines,
        "sentence_lines_of_cases_without_plea_or_trial": n_lines_other_cases,
        "sentence_lines_without_statute": n_no_statute,
        "sentence_lines_statute_version_unknown": basis_counts["unknown"],
        "sentence_lines_dates_conflict": basis_counts["dates_conflict"],
        "sentence_lines_version_from_offense_dates": basis_counts["offense_dates"],
        "sentence_lines_version_from_sentence_date": basis_counts["sentence_date"],
        "sentence_lines_in_analysis": n_lines_in_analysis,
        "case_statute_units_in_analysis": len(units),
        "statute_version_boundaries": [b.isoformat() for b in boundaries],
    }
    return CaseBuild(
        cases=cases,
        units=tuple(units),
        coverage=coverage,
        county_coverage={c: dict(v) for c, v in sorted(county_cov.items())},
    )
