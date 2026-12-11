# SPDX-License-Identifier: Apache-2.0
"""The language rule is enforced at run time on the assembled report (METHOD.md section 2).

Every string in the report, keys and input-derived values included, is checked.
The only exemption is the exact warning text in the ``causal_use_warning``
field. A hit stops the run with an error naming the JSON path and the token, and
no report is written; no input value is relabelled.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import Tables
from trial_penalty_method import CAUSAL_USE_WARNING, build_report
from trial_penalty_method.__main__ import main
from trial_penalty_method.fixture import generate
from trial_penalty_method.report import (
    ForbiddenTokenError,
    check_report_language,
)


def _tables(**kwargs) -> Tables:
    t = Tables()
    t.add_cases(3, method="plea", **kwargs)
    t.add_cases(3, method="trial", **kwargs)
    return t


def test_a_clean_report_passes_and_keeps_the_warning() -> None:
    rep = build_report(**generate())
    check_report_language(rep)  # does not raise
    assert rep["causal_use_warning"] == CAUSAL_USE_WARNING


def test_an_input_statute_with_a_token_stops_the_run() -> None:
    t = _tables(statute="SYN-BIAS-1")
    with pytest.raises(ForbiddenTokenError) as err:
        build_report(**t.as_kwargs())
    msg = str(err.value)
    assert "$.cells[0].statute" in msg
    assert "'bias'" in msg


def test_a_published_race_label_with_a_token_names_value_and_key_paths() -> None:
    t = _tables(race="Synthetic Prejudice Group")
    with pytest.raises(ForbiddenTokenError) as err:
        build_report(**t.as_kwargs())
    msg = str(err.value)
    assert "'prejudice'" in msg
    assert ".group:" in msg  # the cell's group value
    assert '.group_sizes["Synthetic Prejudice Group"] (key)' in msg
    paths = err.value.violations
    assert "$.cells[0].statute" not in paths  # the statute here is clean
    assert all(tokens == ["prejudice"] for tokens in paths.values())


def test_every_path_is_kept_and_the_message_is_capped() -> None:
    t = Tables()
    for arm in ("plea", "trial"):
        for n in range(30):
            t.add_cases(1, method=arm, statute=f"SYN-BIAS-{n}")
    with pytest.raises(ForbiddenTokenError) as err:
        build_report(**t.as_kwargs())
    paths = err.value.violations
    assert len(paths) == 30 * 6  # 30 strata x 6 cells (all, race, sex x 2 outcomes)
    assert all(p.endswith(".statute") for p in paths)
    msg = str(err.value)
    assert "['bias'] at 180 JSON path(s)" in msg
    assert "and 160 more" in msg


def test_an_input_county_with_a_token_stops_the_run() -> None:
    t = _tables(county="SYNTHETIC CORRUPT COUNTY")
    with pytest.raises(ForbiddenTokenError, match="'corrupt'"):
        build_report(**t.as_kwargs())


def test_the_exemption_is_only_the_exact_warning_in_its_own_field() -> None:
    rep = build_report(**_tables().as_kwargs())
    changed = dict(rep, causal_use_warning=CAUSAL_USE_WARNING + " bias")
    with pytest.raises(ForbiddenTokenError, match=r"\$\.causal_use_warning"):
        check_report_language(changed)
    copied = dict(rep, extra_note=CAUSAL_USE_WARNING)
    with pytest.raises(ForbiddenTokenError, match=r"\$\.extra_note"):
        check_report_language(copied)


def test_the_cli_writes_no_report_when_the_check_fails(tmp_path: Path) -> None:
    t = _tables(statute="SYN-BIAS-1")
    for name, rows in t.as_kwargs().items():
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "report.json"
    with pytest.raises(ForbiddenTokenError):
        main(["run", "--input-dir", str(tmp_path), "--out", str(out)])
    assert not out.exists()
