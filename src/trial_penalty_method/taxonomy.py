# SPDX-License-Identifier: Apache-2.0
"""Pre-registered, unit-tested value maps.

- METHOD_CLASS_MAP: OSCN ``disposition_method`` strings to an actor/mode class.
  Ported verbatim from the source classifier (see METHOD.md section 3). Unknown
  non-empty strings fall through to ``other``; empty means no method recorded.
- normalize_race / normalize_sex: race is passed through verbatim; the only
  rewrite is the explicit ``unknown`` bucket. Sex maps the published codes to a
  two-value set plus ``unknown``. Nothing is ever inferred (METHOD.md section 4).
- normalize_statute: the statute code a sentence line carries, reduced to its
  base section (METHOD.md section 7).
"""

from __future__ import annotations

import re

_WS_RE = re.compile(r"\s+")

UNKNOWN = "unknown"
DEMOGRAPHIC_UNKNOWN = "demographic_unknown"
# The group names the code itself generates for missing data. A published value
# is compared to them exactly (case included), so "Unknown" stays a published
# category and can never merge with the ``unknown`` bucket.
RESERVED_GROUP_NAMES = frozenset({UNKNOWN, DEMOGRAPHIC_UNKNOWN})

VALID_METHOD_CLASSES = frozenset(
    {"plea", "trial", "prosecutor_initiated", "judicial", "other"}
)

METHOD_CLASS_MAP: dict[str, str] = {
    # plea
    "GUILTY PLEA": "plea",
    "NOLO CONTENDERE PLEA": "plea",
    "ALFORD PLEA": "plea",
    "DEFERRED/ACCELERATED GUILTY": "plea",
    "DEFERRED/ EXPUNGE DENIED": "plea",
    # prosecutor_initiated
    "DISMISSED- REQUEST OF THE STATE": "prosecutor_initiated",
    "DISMISSED- PROSECUTION WITNESS FAILED TO APPEAR": "prosecutor_initiated",
    "STATE DECLINED TO FILE CHARGES": "prosecutor_initiated",
    # judicial
    "DISMISSED BY COURT": "judicial",
    "DISMISSED WITH COSTS": "judicial",
    "JUDGE": "judicial",
    "DEMURRER SUSTAINED AT PRELIMINARY HEARING": "judicial",
    "WRIT OF HABEAS CORPUS HEARD BY COURT": "judicial",
    # trial
    "JURY TRIAL": "trial",
    "NON-JURY TRIAL": "trial",
    # other
    "OTHER": "other",
    "BOND FORFEITED": "other",
    "TRANSFERRED/ CASE FILED": "other",
    "DISMISSED- TRANSFERRED TO ANOTHER JURISDICTION": "other",
    "DISMISSED- SETTLED": "other",
    "CONTESTED": "other",
    "PROPERTY HEARING HELD": "other",
}


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    s = _WS_RE.sub(" ", value.strip()).upper()
    return s or None


def method_class_for(disposition_method: str | None) -> str | None:
    """Map a raw OSCN ``disposition_method`` string to its class.

    None or blank -> None (no method recorded). Recognized -> its class.
    Present but unrecognized -> ``other`` (never a guessed plea or trial).
    """
    key = _norm(disposition_method)
    if key is None:
        return None
    return METHOD_CLASS_MAP.get(key, "other")


def normalize_county(county: str) -> str:
    """Upper-case and collapse whitespace; an empty county is rejected."""
    out = " ".join((county or "").strip().upper().split())
    if not out:
        raise ValueError("county must be non-empty")
    return out


def unpad_doc_number(doc_number: str | None) -> str | None:
    """Strip whitespace and leading zeros. Blank (or all zeros) -> None."""
    if doc_number is None:
        return None
    out = str(doc_number).strip().lstrip("0")
    return out or None


# Race: the source categories are used verbatim. Only these tokens become the
# explicit unknown bucket: null, blank and "Not Reported".
_RACE_UNKNOWN_TOKENS = frozenset({"", "not reported"})


def normalize_race(raw: str | None) -> str:
    """Return the published race value verbatim, or ``unknown``.

    Whitespace at the ends is trimmed; case and wording are kept exactly as
    published. ``None``, blank and ``Not Reported`` -> ``unknown``. A value
    equal to a reserved bucket name (exactly, after trimming) raises
    ``ValueError``; any other spelling, such as ``Unknown``, is published.
    """
    if raw is None:
        return UNKNOWN
    text = str(raw).strip()
    if text.lower() in _RACE_UNKNOWN_TOKENS:
        return UNKNOWN
    if text in RESERVED_GROUP_NAMES:
        # A source value equal to a bucket name would be indistinguishable from it.
        raise ValueError(
            f"race value {text!r} equals a reserved bucket name; "
            f"{sorted(RESERVED_GROUP_NAMES)} are reserved for the missing-data buckets"
        )
    return text


# Sex: the pre-registered map. Vendor ``sex`` uses M/F/U; the live scrape's
# ``gender`` uses Male/Female/null.
SEX_MAP: dict[str, str] = {
    "m": "Male",
    "male": "Male",
    "f": "Female",
    "female": "Female",
    "u": UNKNOWN,
}


def normalize_sex(raw: str | None) -> str:
    """Map a published sex/gender code to ``Male``, ``Female`` or ``unknown``.

    ``None`` and blank -> ``unknown``. Any other value raises ``ValueError``:
    an unmapped code is surfaced, never guessed.
    """
    if raw is None:
        return UNKNOWN
    text = str(raw).strip()
    if not text:
        return UNKNOWN
    try:
        return SEX_MAP[text.lower()]
    except KeyError:
        raise ValueError(f"unmapped sex/gender code: {text!r}") from None


_STATUTE_QUALIFIER_RE = re.compile(r"[(\[].*$", re.DOTALL)
_STATUTE_TITLE_SPACE_RE = re.compile(r"^(\d+)\s+(\d)")


def normalize_statute(raw: str | None) -> str | None:
    """Reduce a recorded statute code to the base section used as a stratum.

    1. Drop everything from the first ``(`` or ``[`` onward (subsection and
       bracket qualifiers, e.g. ``21-701.8[1]`` -> ``21-701.8``).
    2. Join a leading title number to the section with a hyphen when they are
       separated only by whitespace (``21 701.8`` -> ``21-701.8``).
    3. Trim and collapse internal whitespace.

    Blank -> ``None`` (the line has no statute and is excluded and counted).
    """
    if raw is None:
        return None
    text = _STATUTE_QUALIFIER_RE.sub("", str(raw))
    text = _STATUTE_TITLE_SPACE_RE.sub(r"\1-\2", text.strip(), count=1)
    text = _WS_RE.sub(" ", text).strip()
    return text or None
