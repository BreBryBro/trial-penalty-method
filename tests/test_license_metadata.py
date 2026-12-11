# SPDX-License-Identifier: Apache-2.0
"""Every Python file carries its SPDX identifier, and the distribution ships the
license texts and the NOTICE attribution file (Apache-2.0 Section 4(d))."""

from __future__ import annotations

import pathlib
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
TAG = "SPDX-License-Identifier: Apache-2.0"


def test_every_python_file_has_an_spdx_header() -> None:
    files = sorted((ROOT / "src").rglob("*.py")) + sorted((ROOT / "tests").rglob("*.py"))
    assert files, "positive control: no Python files found"
    missing = [
        str(p.relative_to(ROOT))
        for p in files
        if not any(TAG in line for line in p.read_text(encoding="utf-8").splitlines()[:3])
    ]
    assert missing == [], f"add '# {TAG}' within the first 3 lines of: {missing}"


def test_distribution_ships_license_texts_and_notice() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "Apache-2.0"
    assert {"LICENSE", "LICENSE-docs", "NOTICE"} <= set(project["license-files"])
    for name in ("LICENSE", "LICENSE-docs", "NOTICE"):
        assert (ROOT / name).is_file(), name


def test_notice_names_the_copyright_holder_and_canonical_source() -> None:
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert "Copyright 2026 ParaProServices, LLC" in notice
    assert "https://github.com/ParaProServices/trial-penalty-method" in notice
