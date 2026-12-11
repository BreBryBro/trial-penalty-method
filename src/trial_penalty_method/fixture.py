# SPDX-License-Identifier: Apache-2.0
"""Seeded generator of clearly fake input tables.

Every value is synthetic. Counties are named ``SYNTHETIC COUNTY A``..., case
numbers start ``SYN-``, DOC numbers start ``SYN`` (real DOC numbers are numeric,
so these cannot collide with one), statutes are ``SYN-STATUTE-1``..., and race
categories are placeholder labels (``Synthetic Group A``...) rather than the
published ODOC list. The sex codes (M/F/U, Male/Female/null) are the published
code sets, used so the normalization map is exercised. Dates are drawn at random
between 2019 and 2026. The distributions are invented and say nothing about
Oklahoma.
"""

from __future__ import annotations

import json
import math
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

SYN_RACES = ("Synthetic Group A", "Synthetic Group B", "Synthetic Group C")

# (county, statute, number of cases, trial probability)
_STRATA = (
    ("SYNTHETIC COUNTY A", "SYN-STATUTE-1", 4200, 0.30),
    ("SYNTHETIC COUNTY A", "SYN-STATUTE-2", 900, 0.10),
    ("SYNTHETIC COUNTY B", "SYN-STATUTE-1", 700, 0.15),
)

_EARLY_OFFENSE = (date(2019, 1, 1), date(2025, 10, 31))
_LATE_OFFENSE = (date(2026, 1, 2), date(2026, 5, 31))


def _draw(rng: random.Random, span: tuple[date, date]) -> date:
    return date.fromordinal(rng.randint(span[0].toordinal(), span[1].toordinal()))


def generate(seed: int = 20261206) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    charges: list[dict[str, Any]] = []
    lines: list[dict[str, Any]] = []
    people: list[dict[str, Any]] = []
    serial = 0

    for county, statute, n_cases, p_trial in _STRATA:
        for _ in range(n_cases):
            serial += 1
            case_number = f"SYN-{serial:06d}"
            is_trial = rng.random() < p_trial
            offense = _draw(
                rng, _LATE_OFFENSE if rng.random() < 0.06 else _EARLY_OFFENSE
            )
            sentenced = offense + timedelta(days=rng.randint(30, 300))
            n_charges = rng.randint(1, 3)
            for i in range(n_charges):
                if i == 0:
                    cls = "trial" if is_trial else "plea"
                else:
                    cls = rng.choice(["plea", "judicial", "prosecutor_initiated", None])
                row: dict[str, Any] = {
                    "county": county,
                    "case_number": case_number,
                    "offense_date": None
                    if rng.random() < 0.05
                    else offense.isoformat(),
                }
                if rng.random() < 0.2 and cls in ("plea", "trial"):
                    row["disposition_method"] = (
                        "Jury Trial" if cls == "trial" else "Guilty Plea"
                    )
                else:
                    row["disposition_method_class"] = cls
                charges.append(row)

            doc_digits = f"{serial:07d}"
            doc = None if rng.random() < 0.03 else f"SYN{doc_digits}"
            life = rng.random() < (0.06 if is_trial else 0.02)
            base = math.exp(rng.gauss(1.6 if not is_trial else 2.1, 0.6))
            for j in range(rng.randint(1, 2)):
                term = round(base * (1.0 if j == 0 else rng.uniform(0.3, 1.0)), 2)
                if rng.random() < 0.02:
                    term = 0.0  # excluded: not in (0, 200)
                line_statute: str | None = (
                    statute if j == 0 else rng.choice([statute, "SYN-STATUTE-3"])
                )
                u = rng.random()
                if u < 0.04:
                    line_statute = None  # excluded: no statute
                elif u < 0.14:
                    line_statute = f"{line_statute} (A)"  # qualifier, stripped
                lines.append(
                    {
                        "county": county,
                        "case_number": case_number,
                        "doc_number": doc,
                        "statute": line_statute,
                        "sentence_date": sentenced.isoformat(),
                        "incarcerated_term_years": term,
                        "is_life": life and j == 0,
                        "is_death": False,
                        "is_lwop": False,
                    }
                )

            if doc is None or rng.random() < 0.04:
                continue  # no person row: lands in demographic_unknown
            race = rng.choices(SYN_RACES + ("Not Reported",), weights=(45, 35, 12, 8))[
                0
            ]
            u = rng.random()
            if u < 0.80:
                people.append(_vendor_row(doc, race, rng))
            elif u < 0.95:
                people.append(_scrape_row(doc, race, rng))
            else:
                people.append(_vendor_row(doc, race, rng))
                scrape_race = race if rng.random() < 0.7 else rng.choice(SYN_RACES)
                people.append(_scrape_row(doc, scrape_race, rng))

    # One case with no sentence lines, one with only non-plea/trial charges.
    serial += 1
    charges.append(
        {
            "county": "SYNTHETIC COUNTY B",
            "case_number": f"SYN-{serial:06d}",
            "offense_date": "2021-03-01",
            "disposition_method_class": "plea",
        }
    )
    serial += 1
    charges.append(
        {
            "county": "SYNTHETIC COUNTY B",
            "case_number": f"SYN-{serial:06d}",
            "offense_date": "2021-03-01",
            "disposition_method_class": "judicial",
        }
    )
    return {
        "charge_dispositions": charges,
        "sentence_lines": lines,
        "person_demographics": people,
    }


def _vendor_row(doc: str, race: str, rng: random.Random) -> dict[str, Any]:
    sex = rng.choices(("M", "F", "U"), weights=(70, 20, 10))[0]
    return {"doc_number": "000" + doc, "source": "vendor", "race": race, "sex": sex}


def _scrape_row(doc: str, race: str, rng: random.Random) -> dict[str, Any]:
    sex = rng.choices(("Male", "Female", None), weights=(75, 22, 3))[0]
    return {
        "doc_number": doc,
        "source": "scrape",
        "race": None if race == "Not Reported" and rng.random() < 0.5 else race,
        "sex": sex,
    }


def write(out_dir: Path, seed: int = 20261206) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, rows in generate(seed).items():
        path = out_dir / f"synthetic_{name}.json"
        path.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        written.append(path)
    return written
