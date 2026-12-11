# SPDX-License-Identifier: Apache-2.0
"""Open, reproducible method for a descriptive plea-vs-trial sentencing comparison.

v0.1 ships code, schema and a synthetic fixture only. It contains no findings and
no data rows. See METHOD.md for the method and its sources.
"""

__version__ = "0.1.0"

from .governance import (  # noqa: E402
    APPROVED_LABEL,
    CAUSAL_USE_WARNING,
    ESTIMAND,
    FORBIDDEN_TOKENS,
    MIN_SAMPLE_N_FLOOR,
    find_forbidden_tokens,
)
from .report import build_report, render_json  # noqa: E402

__all__ = [
    "APPROVED_LABEL",
    "CAUSAL_USE_WARNING",
    "ESTIMAND",
    "FORBIDDEN_TOKENS",
    "MIN_SAMPLE_N_FLOOR",
    "__version__",
    "build_report",
    "find_forbidden_tokens",
    "render_json",
]
