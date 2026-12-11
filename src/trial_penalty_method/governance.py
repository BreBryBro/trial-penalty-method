# SPDX-License-Identifier: Apache-2.0
"""Governance constants that travel with every artifact this package emits.

- ESTIMAND and CAUSAL_USE_WARNING: the method is descriptive (METHOD.md section 1).
- FORBIDDEN_TOKENS: the language rule (METHOD.md section 2).
- MIN_SAMPLE_N_FLOOR: the per-arm floor (METHOD.md section 7).
- APPROVED_LABEL: the label of every demographic cell and group contrast.

Nothing in this module may be weakened without a new method version.
"""

from __future__ import annotations

ESTIMAND = "descriptive"

APPROVED_LABEL = "demographic-disparity association"
BASE_LABEL = "plea-vs-trial outcome association"

MIN_SAMPLE_N_FLOOR = 250

# One contiguous string so the forbidden-token check can exempt exactly this text
# and nothing else. It negates the readings the check forbids, so it necessarily
# contains some of the forbidden substrings.
CAUSAL_USE_WARNING = (
    "DESCRIPTIVE USE ONLY: these figures are associations between how a case was resolved "
    "(plea or trial) and its recorded sentence, and demographic-disparity associations within "
    "legally relevant strata. They are not estimates of any causal effect of going to trial or "
    "of any demographic characteristic. They are not evidence of discrimination, disparate "
    "treatment, intent, animus, or bias by any person, court, or county. Residual confounding "
    "remains (charge severity, criminal history and other factors are not fully captured by the "
    "strata); no figure here is a causal estimate."
)

# Case-insensitive substrings, in three blocks: claims about defence counsel,
# claims about prosecutors and judges, and demographic attribution claims. Some
# tokens are meant to forbid a phrase only as an attributive claim; a substring
# check cannot read intent, so every token is applied unconditionally, which is
# the stricter reading.
FORBIDDEN_TOKENS: tuple[str, ...] = (
    # claims about defence counsel
    "ineffective",
    "strickland",
    "iac",
    "incompetent",
    "incompetence",
    "competence",
    "performance of counsel",
    "quality of counsel",
    "better lawyer",
    "worse lawyer",
    "win rate",
    # claims about prosecutors and judges
    "prosecutorial misconduct",
    "prosecutorial intent",
    "judicial bias",
    "biased judge",
    "corrupt",
    "quid pro quo",
    "conviction rate",
    # demographic attribution claims
    "discrimination",
    "discriminatory",
    "racist",
    "racism",
    "biased",
    "bias",
    "disparate treatment",
    "animus",
    "prejudice",
    "profiling",
    "systemic racism",
)


def find_forbidden_tokens(
    text: str, *, exempt: tuple[str, ...] = (CAUSAL_USE_WARNING,)
) -> list[str]:
    """Return the sorted forbidden substrings present in ``text``.

    ``exempt`` phrases are blanked out first, matched exactly (case included), and
    only then is the rest lower-cased for the token scan. The default exempts only
    the exact CAUSAL_USE_WARNING string; the same token anywhere else, including
    in a copy of the warning in another case, is still reported.
    """
    for phrase in exempt:
        text = text.replace(phrase, " ")
    haystack = text.lower()
    return sorted({token for token in FORBIDDEN_TOKENS if token in haystack})
