# SPDX-License-Identifier: Apache-2.0
"""Statistics against independent implementations, schema validation, fixture and CLI."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest
from helpers import Tables, cells
from jsonschema import Draft202012Validator
from scipy import stats as sps
from trial_penalty_method import build_report
from trial_penalty_method.__main__ import main
from trial_penalty_method.fixture import generate
from trial_penalty_method.stats import (
    cohens_d,
    cohens_h,
    fisher_exact_2x2,
    mean_contrast,
    percentile_cont,
    sample_sd,
    share_contrast,
    welch_difference_ci,
    welch_t,
    wilson_ci,
    z_test_valid,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema"


def _validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


# ------------------------------------------------------------------ statistics


def test_fisher_matches_scipy() -> None:
    for table in [(3, 1, 1, 3), (10, 2, 3, 15), (1, 300, 9, 250), (0, 5, 4, 1)]:
        a, b, c, d = table
        ours = fisher_exact_2x2(a, b, c, d)
        ref = sps.fisher_exact([[a, b], [c, d]], alternative="two-sided").pvalue
        assert ours == pytest.approx(ref, rel=1e-9)
    assert fisher_exact_2x2(3, 1, 1, 3) == pytest.approx(34 / 70, rel=1e-12)


def test_fisher_with_no_events_or_all_events_pooled_is_one() -> None:
    # Both arms non-empty, and the pooled event count is 0 or n: the margins
    # admit exactly one table, so the two-sided p is 1.0, as in SciPy.
    for table in [(0, 250, 0, 250), (0, 1, 0, 1), (3, 0, 7, 0), (250, 0, 260, 0)]:
        a, b, c, d = table
        ref = sps.fisher_exact([[a, b], [c, d]], alternative="two-sided").pvalue
        assert ref == 1.0
        assert fisher_exact_2x2(a, b, c, d) == 1.0
    # An empty arm still has no test.
    assert fisher_exact_2x2(0, 0, 3, 4) is None
    assert fisher_exact_2x2(2, 3, 0, 0) is None


def test_share_cell_with_no_life_death_unit_reports_fisher_p_of_one() -> None:
    t = Tables()
    t.add_cases(250, method="plea")
    t.add_cases(250, method="trial")
    rep = build_report(**t.as_kwargs())
    (share,) = cells(rep, dimension="all", outcome="life_death_share")
    assert share["status"] == "OK"
    assert share["estimate"]["test"] == "fisher_exact_two_sided"
    assert share["estimate"]["p_value"] == 1.0
    assert list(_validator("report").iter_errors(json.loads(json.dumps(rep)))) == []


def test_wilson_contains_the_point_and_clamps() -> None:
    lo, hi = wilson_ci(30, 300)
    assert lo < 0.1 < hi
    assert wilson_ci(0, 300)[0] == 0.0 and wilson_ci(300, 300)[1] == 1.0
    # Closed form check against the textbook expression evaluated independently.
    z = sps.norm.ppf(0.975)
    p, n = 30 / 300, 300
    center = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    assert (lo, hi) == pytest.approx((center - half, center + half), rel=1e-12)


def test_welch_matches_scipy_on_raw_data() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(9.0, 4.0, 300)
    y = rng.normal(5.0, 2.0, 400)
    mx, my = float(x.mean()), float(y.mean())
    sx, sy = sample_sd(list(x)), sample_sd(list(y))
    assert sx == pytest.approx(float(x.std(ddof=1)), rel=1e-12)
    ref = sps.ttest_ind(x, y, equal_var=False)
    t, p = welch_t(mx, sx, 300, my, sy, 400)
    assert t == pytest.approx(ref.statistic, rel=1e-9) and p == pytest.approx(
        ref.pvalue, rel=1e-6, abs=1e-300
    )
    lo, hi = welch_difference_ci(mx, sx, 300, my, sy, 400)
    ci = ref.confidence_interval(0.95)
    assert (lo, hi) == pytest.approx((ci.low, ci.high), rel=1e-9)
    pooled = math.sqrt((299 * sx**2 + 399 * sy**2) / 698)
    assert cohens_d(mx, sx, 300, my, sy, 400) == pytest.approx(
        (mx - my) / pooled, rel=1e-12
    )


def test_percentile_matches_numpy_linear() -> None:
    vals = [1.0, 2.5, 2.5, 4.0, 10.0, 11.0, 30.0]
    for q in (0.25, 0.5, 0.75):
        assert percentile_cont(vals, q) == pytest.approx(
            float(np.percentile(vals, q * 100)), rel=1e-12
        )


def test_small_arm_guard_routes_to_fisher() -> None:
    assert z_test_valid(2, 260, 3, 260) is False
    assert z_test_valid(20, 260, 30, 260) is True
    t = Tables()
    t.add_cases(400, method="plea")  # no life cases
    t.add_cases(260, method="trial", life_every=130)  # 2 life cases
    rep = build_report(**t.as_kwargs())
    (share,) = cells(rep, dimension="all", outcome="life_death_share")
    assert share["status"] == "OK"
    assert (
        share["estimate"]["test"] == "fisher_exact_two_sided"
        and share["estimate"]["z"] is None
    )
    assert share["estimate"]["cohens_h"] == pytest.approx(cohens_h(2 / 260, 0.0))


def test_two_term_mean_contrast_is_welch() -> None:
    rng = np.random.default_rng(3)
    x = rng.normal(9.0, 4.0, 300)
    y = rng.normal(5.0, 2.0, 400)
    sx, sy = sample_sd(list(x)), sample_sd(list(y))
    res = mean_contrast(
        [(1.0, float(x.mean()), sx, 300), (-1.0, float(y.mean()), sy, 400)]
    )
    ref = sps.ttest_ind(x, y, equal_var=False)
    ci = ref.confidence_interval(0.95)
    assert res["t"] == pytest.approx(ref.statistic, rel=1e-9)
    assert res["p_value"] == pytest.approx(ref.pvalue, rel=1e-6, abs=1e-300)
    assert (res["ci_low"], res["ci_high"]) == pytest.approx((ci.low, ci.high), rel=1e-9)
    assert res["df"] == pytest.approx(ref.df, rel=1e-9)


def test_mean_contrast_without_a_defined_sd_reports_only_the_estimate() -> None:
    res = mean_contrast([(1.0, 5.0, None, 300), (-1.0, 3.0, 1.0, 300)])
    assert res["estimate"] == 2.0
    assert res["ci_low"] is None and res["t"] is None and res["p_value"] is None


def test_two_term_share_contrast_is_the_unpooled_wald_difference() -> None:
    res = share_contrast([(1.0, 60, 300), (-1.0, 30, 300)])
    p1, p2 = 0.2, 0.1
    se = math.sqrt(p1 * (1 - p1) / 300 + p2 * (1 - p2) / 300)
    z = sps.norm.ppf(0.975)
    assert res["estimate"] == pytest.approx(0.1, rel=1e-12)
    assert (res["ci_low"], res["ci_high"]) == pytest.approx(
        (0.1 - z * se, 0.1 + z * se), rel=1e-9
    )
    assert res["z"] == pytest.approx(0.1 / se, rel=1e-12)
    assert res["p_value"] == pytest.approx(2 * sps.norm.sf(0.1 / se), rel=1e-9)
    small = share_contrast([(1.0, 4, 300), (-1.0, 30, 300)])
    assert small["z"] is None and small["ci_low"] is None
    assert small["estimate"] == pytest.approx(4 / 300 - 0.1)


# ------------------------------------------------------------------ schema


def test_fixture_tables_validate_against_input_schemas() -> None:
    data = generate()
    pairs = {
        "charge_dispositions": "charge_disposition",
        "sentence_lines": "sentence_line",
        "person_demographics": "person_demographic",
    }
    for table, schema in pairs.items():
        errors = list(_validator(schema).iter_errors(data[table]))
        assert errors == [], (table, errors[:3])


def test_report_validates_against_output_schema() -> None:
    rep = build_report(**generate())
    errors = list(_validator("report").iter_errors(json.loads(json.dumps(rep))))
    assert errors == [], errors[:3]


def test_schema_enums_match_the_code() -> None:
    from trial_penalty_method.taxonomy import SEX_MAP, VALID_METHOD_CLASSES

    cd = json.loads(
        (SCHEMA / "charge_disposition.schema.json").read_text(encoding="utf-8")
    )
    enum = set(cd["items"]["properties"]["disposition_method_class"]["enum"]) - {None}
    assert enum == set(VALID_METHOD_CLASSES)
    pd = json.loads(
        (SCHEMA / "person_demographic.schema.json").read_text(encoding="utf-8")
    )
    sex_enum = {s.lower() for s in pd["items"]["properties"]["sex"]["enum"] if s}
    assert sex_enum == set(SEX_MAP)


# ------------------------------------------------------------------ fixture and CLI


def test_fixture_is_seeded_and_clearly_synthetic() -> None:
    a, b = generate(5), generate(5)
    assert a == b and generate(6) != a
    for row in a["sentence_lines"]:
        assert row["county"].startswith("SYNTHETIC COUNTY ")
        assert row["case_number"].startswith("SYN-")
        assert row["doc_number"] is None or row["doc_number"].startswith("SYN")
    for row in a["person_demographics"]:
        assert row["doc_number"].lstrip("0").startswith("SYN")
        assert row["race"] in (None, "Not Reported") or row["race"].startswith(
            "Synthetic Group "
        )


def test_cli_round_trip(tmp_path: Path) -> None:
    assert main(["fixture", "--out-dir", str(tmp_path)]) == 0
    out = tmp_path / "report.json"
    assert (
        main(
            [
                "run",
                "--input-dir",
                str(tmp_path),
                "--prefix",
                "synthetic_",
                "--out",
                str(out),
            ]
        )
        == 0
    )
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep == json.loads(json.dumps(build_report(**generate())))


def test_cli_reads_the_three_table_names_with_an_empty_default_prefix(
    tmp_path: Path,
) -> None:
    names = ("charge_dispositions", "sentence_lines", "person_demographics")
    for name, rows in generate().items():
        assert name in names
        (tmp_path / f"{name}.json").write_text(json.dumps(rows), encoding="utf-8")
    out = tmp_path / "report.json"
    assert main(["run", "--input-dir", str(tmp_path), "--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8")) == json.loads(
        json.dumps(build_report(**generate()))
    )
    (tmp_path / "sentence_lines.json").unlink()
    with pytest.raises(FileNotFoundError, match="sentence_lines.json"):
        main(["run", "--input-dir", str(tmp_path), "--out", str(out)])
