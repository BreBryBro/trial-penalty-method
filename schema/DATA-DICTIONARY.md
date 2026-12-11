# Data dictionary

Human-readable companion to the JSON Schema files in this folder. Licensed CC BY 4.0. Field names
and allowed values here are the ones the code reads and writes; `tests/test_stats_schema_cli.py`
validates the synthetic fixture and a generated report against the schema files.

Each input table is a JSON array of objects. A case is identified by `county` plus `case_number`;
`county` is upper-cased and its whitespace collapsed before use, so it must match across tables
after that normalization. "Not blank" means at least one character other than whitespace.

Dates are ISO dates, `YYYY-MM-DD`, and must be real calendar dates. The schema marks them
`"format": "date"`; a JSON Schema validator checks that only when format assertion is enabled (the
tests enable it), and the code rejects an impossible date when it reads the row.

## Statute versions: working assumption

`offense_date` (in `charge_disposition`) and `statute_version` (in the report) assign each statute
version by offense date. That rests on an assumption, not on the statute:

> **Working assumption (operator), unverified:** the 2026 classes apply by offense date. The
> statute's effective date is 2026-01-01 (Laws 2024, c. 366). The statute does not say how it
> reaches offenses committed earlier.

The effective date comes from the history note on 21 O.S. §§ 20A-20L and 20O-20Q: "Added by Laws
2024, c. 366 ... eff. Jan. 1, 2026". See METHOD.md section 7.

## Input: `charge_disposition` (one row per charge; from OSCN court records)

| Field                      | Type           | Allowed values                                                     | Meaning                                                                                                        |
| -------------------------- | -------------- | ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------- |
| `county`                   | string         | not blank                                                          | County of the court case                                                                                       |
| `case_number`              | string         | not blank                                                          | Court case number                                                                                              |
| `offense_date`             | date or null   | ISO date                                                           | Offense date of the charge. Used only to settle the statute version, under the working assumption above (METHOD.md section 7) |
| `disposition_method_class` | string or null | `plea`, `trial`, `prosecutor_initiated`, `judicial`, `other`, null | How the charge was resolved. null = no method recorded; the charge is not read for the case's method          |
| `disposition_method`       | string or null | any OSCN `disposition_method` string                               | Used only when `disposition_method_class` is absent; mapped by the table in `taxonomy.py`, unknown -> `other` |

A row must carry at least one of the last two fields.

## Input: `sentence_line` (one row per sentence line; from ODOC's public vendor extract)

The lines of one case that share a statute and statute version collapse into one case-statute
unit, the unit of analysis (METHOD.md section 3): the unit is life/death if any of its lines is, and
otherwise its finite term is the longest line term strictly between 0 and 200 years.

| Field                     | Type           | Allowed values | Meaning                                                                                                                                           |
| ------------------------- | -------------- | -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `county`                  | string         | not blank      | County of the court case                                                                                                                          |
| `case_number`             | string         | not blank      | Court case number                                                                                                                                 |
| `doc_number`              | string or null | any            | DOC number of the person sentenced; leading zeros are stripped before joining                                                                    |
| `statute`                 | string or null | any            | Statute code on the line, reduced to its base section before use (METHOD.md section 7). null or blank: the line is excluded and counted         |
| `sentence_date`           | date or null   | ISO date       | Date recorded for the sentence. Used only when the case's offense dates cannot settle the statute version                                       |
| `incarcerated_term_years` | number or null | any            | Incarcerated term in years. Only terms strictly between 0 and 200 count; the unit takes the longest, and a life/death unit has none           |
| `is_life`                 | boolean        | true, false    | Life sentence                                                                                                                                     |
| `is_death`                | boolean        | true, false    | Death sentence                                                                                                                                    |
| `is_lwop`                 | boolean        | true, false    | Life without parole                                                                                                                               |

## Input: `person_demographic` (one row per person per source)

| Field        | Type           | Allowed values                        | Meaning                                                                                              |
| ------------ | -------------- | ------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| `doc_number` | string         | not blank, not only zeros             | DOC number; leading zeros are stripped before joining                                                |
| `source`     | string         | `vendor`, `scrape`                    | `vendor` = ODOC's public vendor extract; `scrape` = the ODOC public offender lookup page             |
| `race`       | string or null | the published categories, verbatim    | Surrounding whitespace is trimmed first; null, empty and `Not Reported` -> `unknown`; every other value is kept exactly as published. The exact values `unknown` and `demographic_unknown` are reserved for the missing-data buckets and are rejected; `Unknown`, `UNKNOWN` and other spellings are published categories |
| `sex`        | string or null | `M`, `F`, `U`, `Male`, `Female`, null | `M`/`Male` -> `Male`; `F`/`Female` -> `Female`; `U`/null -> `unknown`; any other value is an error   |

At most one row per DOC number per source. A person in both sources gets the vendor value; a
difference between the two values after normalization (a vendor `M` and a lookup `Male` do not
differ) is counted, not settled.

## Output: `report`

Top level:

| Field                              | Meaning                                                                                                     |
| ---------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `method_version`                   | Version of this package                                                                                     |
| `estimand`                         | Always `descriptive`                                                                                        |
| `causal_use_warning`               | The descriptive-use warning, verbatim                                                                       |
| `min_sample_n_floor`               | The floor used (250 unless a caller raised it)                                                              |
| `unit_of_analysis`                 | Always `case_statute`                                                                                       |
| `strata`                           | Always `county`, `statute`, `statute_version`                                                               |
| `statute_version_boundaries`       | The boundary dates used to split statutes into versions (default `2026-01-01`; see the note below)          |
| `dimensions`                       | `all`, `race`, `sex`                                                                                        |
| `outcomes`                         | `finite_sentence_years`, `life_death_share`                                                                 |
| `coverage.cases_and_lines`         | Counts of charge rows, cases, sentence lines and case-statute units read, excluded and kept (see below)    |
| `coverage.demographic_join`        | Join coverage, source counts, `demographic_unknown` count, fan-out ratio and bound, source disagreements   |
| `coverage.case_statute_units_of_fanout_cases_excluded` | Units dropped because their case was excluded by the fan-out check (0 at the default bound) |
| `cells`                            | One row per county x statute x statute version x dimension x group x outcome                               |
| `group_contrasts`                  | One row per county x statute x statute version x dimension x pair of published groups x outcome            |

`coverage.cases_and_lines` fields: `charge_rows`, `charge_rows_without_method_class`,
`cases_with_method_class`, `cases_excluded_no_plea_or_trial`, `cases_plea_or_trial`,
`cases_excluded_no_sentence_lines`, `cases_excluded_no_line_in_a_stratum`, `cases_in_analysis`,
`sentence_lines`, `sentence_lines_of_cases_without_plea_or_trial`, `sentence_lines_without_statute`,
`sentence_lines_statute_version_unknown`, `sentence_lines_dates_conflict`,
`sentence_lines_version_from_offense_dates`, `sentence_lines_version_from_sentence_date`,
`sentence_lines_in_analysis`, `case_statute_units_in_analysis`, `statute_version_boundaries`.

`coverage.demographic_join` fields: `candidate_cases`, `matched_cases`, `matched_cases_by_source`,
`cases_without_doc_number`, `cases_unmatched`, `demographic_unknown_cases`, `fanout_cases_excluded`,
`fanout_ratio`, `max_fanout_ratio`, `join_coverage`, `people_in_both_sources`,
`source_disagreements` (per dimension).

### Each cell

| Field                                      | Meaning                                                                                                                  |
| ------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------ |
| `county`, `statute`, `statute_version`     | The stratum. Every cell has all three                                                                                    |
| `dimension`                                | `all`, `race` or `sex`                                                                                                   |
| `group`                                    | `all` under `all`; otherwise a published category, `unknown` or `demographic_unknown`                                    |
| `label`                                    | `plea-vs-trial outcome association` (dimension `all`) or `demographic-disparity association`                             |
| `arms.plea`, `arms.trial`                  | `n_units`, `n_lines` (lines collapsed into the units), `n_life_death`, `n_finite_term` (both in units) for this group in this stratum |
| `group_sizes`                              | Plea and trial unit counts of every group in this stratum and dimension, `unknown` and `demographic_unknown` included    |
| `county_statute_coverage`                  | For the cell's county: `sentence_lines_of_plea_or_trial_cases` and `sentence_lines_in_a_stratum`                         |
| `min_sample_n_floor`                       | The floor applied                                                                                                        |
| `outcome`                                  | `finite_sentence_years` or `life_death_share`                                                                            |
| `floor_applies_to`                         | `n_finite_term` or `n_units`                                                                                             |
| `status`                                   | `OK`, or `INCONCLUSIVE` when either arm is below the floor                                                               |
| `estimate`                                 | null when `INCONCLUSIVE`; otherwise the statistics below                                                                 |

A group has cells only in a stratum where it has at least one unit in either arm. An `unknown` or
`demographic_unknown` bucket with no unit in a stratum appears in that stratum's `group_sizes` with
zero counts and has no cell.

`estimate` for `finite_sentence_years`: per arm `mean_years`, `sd_years`, `median_years`,
`p25_years`, `p75_years`; `trial_minus_plea_mean_years`; `trial_minus_plea_ci95` (Welch-Satterthwaite,
`ci_method = welch_satterthwaite_t`); `welch_t`; `p_value`; `cohens_d`.

`estimate` for `life_death_share`: per arm `share` and `ci95` (Wilson, `ci_method = wilson_score`);
`trial_minus_plea_share`; `cohens_h`; `test` (`two_proportion_z_pooled` or
`fisher_exact_two_sided`); `z` (null when Fisher's exact test is used); `p_value`.

### Each group contrast

A group contrast is `group_a` (trial minus plea) minus `group_b` (trial minus plea), inside one
stratum and one dimension.

| Field                                  | Meaning                                                                                                     |
| -------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `county`, `statute`, `statute_version` | The stratum                                                                                                 |
| `dimension`                            | `race` or `sex`                                                                                             |
| `group_a`, `group_b`                   | Two published categories, `group_a` sorting first as text. Never `unknown` or `demographic_unknown`        |
| `label`                                | Always `demographic-disparity association`                                                                  |
| `contrast`                             | The definition above, as text                                                                               |
| `sides.group_a`, `sides.group_b`       | `plea` and `trial` counts for each side: `n_units`, `n_lines`, `n_life_death`, `n_finite_term`              |
| `group_sizes`                          | Plea and trial unit counts of every group in the stratum and dimension                                      |
| `min_sample_n_floor`                   | The floor applied, to each of the four arms                                                                 |
| `outcome`, `floor_applies_to`          | As for cells                                                                                                |
| `status`                               | `OK`, or `INCONCLUSIVE` when any of the four arms is below the floor                                        |
| `estimate`                             | null when `INCONCLUSIVE`; otherwise the statistics below                                                    |

`estimate` for `finite_sentence_years`: `group_a_trial_minus_plea_mean_years`,
`group_b_trial_minus_plea_mean_years`, `difference_years`, `difference_ci95`
(`ci_method = welch_satterthwaite_t`), `t`, `df`, `p_value`.

`estimate` for `life_death_share`: `group_a_trial_minus_plea_share`,
`group_b_trial_minus_plea_share`, `difference_share`, `difference_ci95`
(`ci_method = wald_unpooled_normal`), `test` (`wald_unpooled_z`, or null when an arm has fewer than 5
life/death units or fewer than 5 other units), `z`, `p_value`.

Cells and contrasts are in a fixed order of their keys and never sorted by an estimate. There is no
rank field.
