# SPDX-License-Identifier: Apache-2.0
"""Command line: ``python -m trial_penalty_method {fixture,run}``.

fixture  write the three synthetic input tables to a directory, named
         synthetic_charge_dispositions.json, synthetic_sentence_lines.json and
         synthetic_person_demographics.json
run      read the three input tables from --input-dir and write the report JSON.
         The files must be named <prefix>charge_dispositions.json,
         <prefix>sentence_lines.json and <prefix>person_demographics.json, each a
         JSON array of rows matching schema/charge_disposition.schema.json,
         schema/sentence_line.schema.json and schema/person_demographic.schema.json.
         --prefix is empty by default; use --prefix synthetic_ for the fixture.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import fixture
from .report import build_report, render_json

TABLES = ("charge_dispositions", "sentence_lines", "person_demographics")


def _load(input_dir: Path, name: str, prefix: str) -> list[dict]:
    path = input_dir / f"{prefix}{name}.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise SystemExit(f"{path}: expected a JSON array")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trial_penalty_method")
    sub = parser.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fixture", help="write synthetic input tables")
    f.add_argument("--out-dir", type=Path, required=True)
    f.add_argument("--seed", type=int, default=20261206)
    r = sub.add_parser("run", help="run the method on input tables")
    r.add_argument("--input-dir", type=Path, required=True)
    r.add_argument("--prefix", default="", help="file name prefix, e.g. 'synthetic_'")
    r.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.cmd == "fixture":
        for p in fixture.write(args.out_dir, args.seed):
            print(p)
        return 0
    tables = {name: _load(args.input_dir, name, args.prefix) for name in TABLES}
    report = build_report(**tables)
    args.out.write_text(render_json(report), encoding="utf-8")
    print(
        f"wrote {args.out} ({len(report['cells'])} cells, "
        f"{len(report['group_contrasts'])} group contrasts)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
