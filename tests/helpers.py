# SPDX-License-Identifier: Apache-2.0
"""Small builders for hand-made synthetic input tables used by the tests."""

from __future__ import annotations

from typing import Any


class Tables:
    def __init__(self) -> None:
        self.charge_dispositions: list[dict[str, Any]] = []
        self.sentence_lines: list[dict[str, Any]] = []
        self.person_demographics: list[dict[str, Any]] = []
        self._serial = 0

    def add_cases(
        self,
        n: int,
        *,
        method: str,
        county: str = "SYNTHETIC COUNTY A",
        statute: str | None = "SYN-STATUTE-1",
        offense_date: str | None = "2021-06-01",
        sentence_date: str | None = "2022-01-15",
        race: str | None = "Synthetic Group A",
        sex: str | None = "M",
        years: float = 5.0,
        life_every: int = 0,
        source: str = "vendor",
        with_person: bool = True,
        with_doc: bool = True,
    ) -> None:
        """Add ``n`` cases, each with one charge and one sentence line."""
        for i in range(n):
            self._serial += 1
            case_number = f"SYN-{self._serial:06d}"
            doc = f"SYN{self._serial:07d}" if with_doc else None
            self.charge_dispositions.append(
                {
                    "county": county,
                    "case_number": case_number,
                    "offense_date": offense_date,
                    "disposition_method_class": method,
                }
            )
            life = bool(life_every) and i % life_every == 0
            self.sentence_lines.append(
                {
                    "county": county,
                    "case_number": case_number,
                    "doc_number": doc,
                    "statute": statute,
                    "sentence_date": sentence_date,
                    "incarcerated_term_years": years + (i % 7) * 0.5,
                    "is_life": life,
                    "is_death": False,
                    "is_lwop": False,
                }
            )
            if with_person and doc is not None:
                self.person_demographics.append(
                    {"doc_number": doc, "source": source, "race": race, "sex": sex}
                )

    def as_kwargs(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "charge_dispositions": self.charge_dispositions,
            "sentence_lines": self.sentence_lines,
            "person_demographics": self.person_demographics,
        }


def cells(report: dict, **match: Any) -> list[dict]:
    return [c for c in report["cells"] if all(c.get(k) == v for k, v in match.items())]


def contrasts(report: dict, **match: Any) -> list[dict]:
    return [
        c
        for c in report["group_contrasts"]
        if all(c.get(k) == v for k, v in match.items())
    ]
