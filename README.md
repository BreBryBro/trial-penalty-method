# Trial-penalty method (v0.1)

An open, reproducible method for measuring the **trial penalty** in Oklahoma from public records.

Repository: <https://github.com/ParaProServices/trial-penalty-method>

## What the trial penalty is, and how this repository measures it

Here, the "trial penalty" is a measured, descriptive quantity: the gap between the recorded
sentences of cases resolved at trial and of cases resolved by plea, compared inside the same county,
the same statute and the same version of that statute. It describes what the records contain. It is
never a cause, and the method does not say why a gap exists. See [METHOD.md](METHOD.md), section 0.

The method reports that gap with its uncertainty. It also reports it separately for each race and
sex group, using the categories the Oklahoma Department of Corrections (ODOC) publishes, and the
difference between two groups' gaps inside the same stratum.

The figures are descriptive. They never attribute a difference to any person, court or county.
Every output carries a warning that says so, and the output tables use neutral labels
("plea-vs-trial outcome association", "demographic-disparity association").

## Why measure it in the open

A number this consequential should be checkable. Publishing the method, the records schema and the
code before any findings means anyone can see exactly how each figure will be produced, rerun it,
and challenge it. The rules are fixed in advance:

- Every comparison is made within one county, statute and statute version. There is no statewide
  headline gap.
- The unit is one case per statute: all sentence lines of a case on the same statute (and statute
  version) count once.
- Every arm of a comparison needs at least **250 case-statute units**. Below that it is reported
  as `INCONCLUSIVE`, with no estimate.
- Race and sex categories are used exactly as published, with an explicit `unknown` group. Group
  sizes are shown beside every figure.
- Nothing is ranked. No county, judge or prosecutor is placed in a list.

## The records

The method is built for three kinds of public record. This repository contains none of them.

- **ODOC's public vendor extract**: sentence records, and race and sex, published free of charge by
  ODOC and linked from <https://oklahoma.gov/doc/media-relations.html>.
- The **ODOC public offender lookup** (<https://okoffender.doc.ok.gov>), for race and sex of people
  the extract does not carry.
- **Court records** from the Oklahoma State Courts Network (OSCN): how each charge was resolved, and
  offense dates.

## What v0.1 contains

| Path          | What it is                                                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------- |
| `METHOD.md`   | The method, rule by rule                                                                                                                    |
| `schema/`     | JSON Schema for the input tables and the output report, and a data dictionary                                                               |
| `src/`        | A small Python package that runs the method on tables matching the schema                                                                   |
| `tests/`      | Tests for the 250 floor, `INCONCLUSIVE`, the `unknown` group, group sizes, statute strata, group contrasts, the no-ranking rule and the language rule |
| `FINDINGS.md` | A placeholder: findings arrive in Q1 2027                                                                                                   |

## What v0.1 does not contain

- **No findings.** Not one number about Oklahoma.
- **No data rows.** No court records, no corrections records, no joined dataset. The only data in
  this repository is a synthetic fixture: invented counties, case numbers, DOC numbers, statutes and
  group labels, generated from a fixed seed. It says nothing about Oklahoma.

## How to run it

Python 3.11 or newer.

```bash
git clone https://github.com/ParaProServices/trial-penalty-method
cd trial-penalty-method
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[test]"

python -m pytest                # run the tests

# generate the synthetic fixture and run the method on it
python -m trial_penalty_method fixture --out-dir fixture-out
python -m trial_penalty_method run --input-dir fixture-out --prefix synthetic_ --out report.json
```

To run it on real records, export the three input tables as JSON arrays that match the schema files
in `schema/`, put them in one directory, and point `run` at it with `--input-dir`. `run` reads
exactly these file names:

| File                       | Rows matching                           |
| -------------------------- | --------------------------------------- |
| `charge_dispositions.json` | `schema/charge_disposition.schema.json` |
| `sentence_lines.json`      | `schema/sentence_line.schema.json`      |
| `person_demographics.json` | `schema/person_demographic.schema.json` |

`--prefix` is put in front of each name and is empty by default. The fixture names its files with
the prefix `synthetic_` (`synthetic_charge_dispositions.json` and so on), which is why the example
above passes `--prefix synthetic_`.

## Roadmap

- **v0.1 (now):** method, records schema, reproducible analysis code, synthetic fixture.
- **Q1 2027:** findings, including by race and sex, with group sizes beside every figure, published
  after a reproducibility check.
- **Later:** a free plain-language guide in English and Spanish.

## Licenses

- Code (`src/`, `tests/`, `pyproject.toml`): Apache License 2.0, in [LICENSE](LICENSE).
- Method write-up and schema documentation (`*.md`, `schema/`): Creative Commons Attribution 4.0
  International, in [LICENSE-docs](LICENSE-docs).

### Attribution

Both licenses require attribution. If you redistribute the code, keep [LICENSE](LICENSE) and
[NOTICE](NOTICE) with it (Apache-2.0 Section 4). If you reuse or adapt the method write-up or schema
documentation, credit it as follows and say whether you changed it (CC BY 4.0 Section 3):

> Trial-penalty method, by David O'Rourke, (c) 2026 ParaProServices, LLC,
> https://github.com/ParaProServices/trial-penalty-method,
> licensed under CC BY 4.0.

## Citing

See [CITATION.cff](CITATION.cff).
