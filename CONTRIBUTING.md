# Contributing

Thank you for looking closely at this method. Questions, corrections and reproductions are the point
of publishing it.

## Ways to help

- **Check the method.** If a rule in `METHOD.md` is unclear, or the code does something the method
  does not say, open an issue that quotes both.
- **Reproduce.** Run the tests and the synthetic fixture, and report any difference in output.
- **Propose a change.** Open an issue before a pull request for anything that changes what a figure
  means.

## Rules every change must keep

These are fixed parts of the method, enforced by tests. A pull request that weakens one will not be
merged.

1. Every output carries `estimand = "descriptive"` and the descriptive-use warning.
2. The forbidden-token test passes over code, schema and documents.
3. Race and sex categories are used as published, with the explicit `unknown` and
   `demographic_unknown` groups, and group sizes beside every cell.
4. Every comparison stays inside one county, statute and statute version. No statewide or pooled
   demographic gap, and `unknown` and `demographic_unknown` are never a side of a group contrast.
5. The floor stays at 250 per arm per cell (and per arm on both sides of a group contrast) or
   higher, and a cell or contrast below it carries no estimate.
6. Nothing is ranked or sorted by an estimate, and no judge, prosecutor or attorney field is added.
7. The public text cites no internal design record; each rule is stated in its own words.

## Data

Do not add real records to this repository, not even a few rows in a test. Tests use the synthetic
fixture or rows built in the test itself, with obviously fake values.

## Running the tests

```bash
pip install -e ".[test]"
python -m pytest
```

## Contributor License Agreement

Before we can merge your first pull request, you need to sign the
[Contributor License Agreement](CLA.md). It is adapted from the Apache Software Foundation's
individual CLA. You keep the copyright in your work and grant ParaProServices, LLC a license to use
and distribute it.

To sign, post this exact comment on your pull request:

```text
I have read the CLA Document and I hereby sign the CLA
```

A bot checks every pull request and records your signature. You sign once, and it covers all your
later pull requests to this repository. To re-run the check, comment `recheck`.

## Licensing of contributions

Code contributions are accepted under the Apache License 2.0. Contributions to the method write-up
and schema documentation are accepted under CC BY 4.0.
