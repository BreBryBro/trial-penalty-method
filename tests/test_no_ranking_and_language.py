# SPDX-License-Identifier: Apache-2.0
"""Non-attribution and no-ranking, the forbidden-token check, and a self-contained public text."""

from __future__ import annotations

import ast
import json
import random
import re
from pathlib import Path

from helpers import Tables
from trial_penalty_method import (
    CAUSAL_USE_WARNING,
    FORBIDDEN_TOKENS,
    build_report,
    find_forbidden_tokens,
    render_json,
)
from trial_penalty_method.fixture import generate

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "src" / "trial_penalty_method"
RANKING_WORDS = re.compile(
    r"rank|top|worst|best|most|least|percentile|leaderboard|sort|order|position",
    re.IGNORECASE,
)


def _keys(obj, out: set[str]) -> set[str]:
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            _keys(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _keys(v, out)
    return out


def _two_strata() -> Tables:
    # County B has a much larger trial-minus-plea gap than county A, but sorts after it.
    t = Tables()
    t.add_cases(300, method="plea", county="SYNTHETIC COUNTY A", years=5.0)
    t.add_cases(300, method="trial", county="SYNTHETIC COUNTY A", years=5.5)
    t.add_cases(300, method="plea", county="SYNTHETIC COUNTY B", years=5.0)
    t.add_cases(300, method="trial", county="SYNTHETIC COUNTY B", years=20.0)
    t.add_cases(300, method="plea", county="SYNTHETIC COUNTY C", years=5.0)
    t.add_cases(300, method="trial", county="SYNTHETIC COUNTY C", years=1.0)
    return t


def test_cells_are_in_lexical_key_order_not_estimate_order() -> None:
    rep = build_report(**_two_strata().as_kwargs())
    finite = [
        c
        for c in rep["cells"]
        if c["dimension"] == "all" and c["outcome"] == "finite_sentence_years"
    ]
    assert [c["county"] for c in finite] == [
        "SYNTHETIC COUNTY A",
        "SYNTHETIC COUNTY B",
        "SYNTHETIC COUNTY C",
    ]
    gaps = [c["estimate"]["trial_minus_plea_mean_years"] for c in finite]
    assert gaps != sorted(gaps) and gaps != sorted(gaps, reverse=True)


def test_output_does_not_depend_on_input_order() -> None:
    t = _two_strata()
    a = render_json(build_report(**t.as_kwargs()))
    rng = random.Random(7)
    shuffled = {k: rng.sample(v, len(v)) for k, v in t.as_kwargs().items()}
    b = render_json(build_report(**shuffled))
    assert a == b


def test_no_ranking_field_anywhere_in_the_output() -> None:
    rep = build_report(**generate())
    keys = _keys(rep, set())
    assert not [k for k in keys if RANKING_WORDS.search(k)]


def test_no_statewide_or_pooled_cell_or_contrast() -> None:
    rep = build_report(**generate())
    for c in rep["cells"] + rep["group_contrasts"]:
        assert c["county"] and c["statute"] and c["statute_version"], (
            "every comparison is inside one county x statute x statute version stratum"
        )


def test_contrasts_are_in_lexical_key_order() -> None:
    rep = build_report(**generate())
    keys = [
        (
            c["county"],
            c["statute"],
            c["statute_version"],
            c["dimension"],
            c["group_a"],
            c["group_b"],
        )
        for c in rep["group_contrasts"]
    ]
    assert keys == sorted(keys)
    for c in rep["group_contrasts"]:
        assert c["group_a"] < c["group_b"]


def test_no_judge_prosecutor_or_attorney_field_in_any_schema() -> None:
    for path in (ROOT / "schema").glob("*.schema.json"):
        keys = _keys(json.loads(path.read_text(encoding="utf-8")), set())
        assert not [
            k
            for k in keys
            if re.search(r"judge|prosecutor|attorney|counsel|lawyer", k, re.IGNORECASE)
        ], path.name


def test_package_offers_no_sort_or_rank_parameter() -> None:
    for path in PKG.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names = [a.arg for a in node.args.args + node.args.kwonlyargs]
                assert not [
                    n for n in names if re.search(r"rank|sort_by|order_by|top", n)
                ], (path.name, node.name)


# ------------------------------------------------------------------ forbidden tokens


def test_check_catches_a_planted_token() -> None:
    assert find_forbidden_tokens("this shows Bias by the court") == ["bias"]
    assert find_forbidden_tokens("a Discriminatory pattern") == ["discriminatory"]
    assert find_forbidden_tokens("no such words here") == []


def test_warning_is_the_only_exemption() -> None:
    assert find_forbidden_tokens(CAUSAL_USE_WARNING) == []
    assert find_forbidden_tokens(CAUSAL_USE_WARNING, exempt=()) != []
    assert find_forbidden_tokens(CAUSAL_USE_WARNING + " bias") == ["bias"]


def test_only_the_exact_warning_text_is_exempt() -> None:
    # A copy of the warning in another case is not the exact text, so its
    # tokens are reported.
    expected = find_forbidden_tokens(CAUSAL_USE_WARNING, exempt=())
    assert find_forbidden_tokens(CAUSAL_USE_WARNING.lower()) == expected
    assert find_forbidden_tokens(CAUSAL_USE_WARNING.upper()) == expected


def test_warning_negates_the_causal_and_attributive_readings() -> None:
    w = CAUSAL_USE_WARNING.lower()
    for phrase in (
        "not estimates of any causal effect",
        "not evidence of discrimination",
        "residual confounding",
    ):
        assert phrase in w


def test_emitted_report_is_clean() -> None:
    rep = build_report(**generate())
    assert find_forbidden_tokens(render_json(rep)) == []


def test_schema_files_are_clean() -> None:
    for path in (ROOT / "schema").glob("*"):
        assert find_forbidden_tokens(path.read_text(encoding="utf-8")) == [], path.name


def test_package_docstrings_and_strings_are_clean() -> None:
    for path in PKG.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value in FORBIDDEN_TOKENS or node.value == CAUSAL_USE_WARNING:
                    continue  # the token list itself and the warning
                assert find_forbidden_tokens(node.value) == [], (
                    path.name,
                    node.value[:80],
                )


def test_comments_are_clean() -> None:
    for path in PKG.glob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if "#" in line:
                comment = line.split("#", 1)[1]
                assert find_forbidden_tokens(comment) == [], (path.name, line)


def test_public_docs_are_clean_outside_the_quoted_rule() -> None:
    marker = re.compile(
        r"<!-- forbidden-token-list:start -->.*?<!-- forbidden-token-list:end -->",
        re.DOTALL,
    )
    for name in (
        "README.md",
        "METHOD.md",
        "FINDINGS.md",
        "CONTRIBUTING.md",
        "schema/DATA-DICTIONARY.md",
    ):
        text = marker.sub(" ", (ROOT / name).read_text(encoding="utf-8"))
        text = text.replace(CAUSAL_USE_WARNING, " ")
        assert find_forbidden_tokens(text) == [], name


# ------------------------------------------------------------------ self-contained public text

SHIPPED_TEXT = ("*.md", "*.cff", "*.toml", "schema/*", "src/**/*.py", "tests/*.py")


def _shipped_files() -> list[Path]:
    out: set[Path] = set()
    for pattern in SHIPPED_TEXT:
        out.update(p for p in ROOT.glob(pattern) if p.is_file())
    return sorted(p for p in out if p.name != "BUILD-REPORT.md")


def test_shipped_files_cite_no_internal_decision_record() -> None:
    files = _shipped_files()
    assert any(p.name == "METHOD.md" for p in files)
    pattern = re.compile(r"\bADR\b|\bADR[- ]?\d")
    for path in files:
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name


def test_build_report_is_kept_out_of_the_published_tree() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "BUILD-REPORT.md" in ignored


def test_output_tables_use_neutral_labels_only() -> None:
    rep = build_report(**generate())
    assert "penalty" not in render_json(rep).lower()
    labels = {c["label"] for c in rep["cells"] + rep["group_contrasts"]}
    assert labels == {
        "plea-vs-trial outcome association",
        "demographic-disparity association",
    }
