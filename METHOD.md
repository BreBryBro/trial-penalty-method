# Method: a descriptive plea-vs-trial sentencing comparison on public Oklahoma records

Method version 0.1.0. This write-up is licensed CC BY 4.0 (see `LICENSE-docs`).

This document states every rule the code in `src/` implements. Where a rule is enforced by a test,
the test file is named.

## 0. What "trial penalty" means here

In this repository, **"trial penalty" is the name of a measured, descriptive quantity**: the gap
between the recorded sentences of cases resolved at trial and of cases resolved by plea, compared
inside the same county, the same statute and the same statute version (section 7). It describes
what the records contain. It is never a cause. It is not a claim about why a gap exists, who or
what produced it, or what would have happened to any case had it been resolved the other way. The
method has no design that could support such a claim.

The name is used in this document and the README. The output tables do not use it: every table
carries a neutral label, "plea-vs-trial outcome association" or "demographic-disparity
association", and the gap itself is reported as "trial minus plea".

## 1. The estimand is descriptive, and the warning travels with every output

Every report the code emits carries `estimand = "descriptive"` and the warning below, verbatim:

> DESCRIPTIVE USE ONLY: these figures are associations between how a case was resolved (plea or trial) and its recorded sentence, and demographic-disparity associations within legally relevant strata. They are not estimates of any causal effect of going to trial or of any demographic characteristic. They are not evidence of discrimination, disparate treatment, intent, animus, or bias by any person, court, or county. Residual confounding remains (charge severity, criminal history and other factors are not fully captured by the strata); no figure here is a causal estimate.

Cells that compare plea and trial without a demographic split are labelled "plea-vs-trial outcome
association". Cells for a race or sex group, and every group contrast (section 8), are labelled
"demographic-disparity association".

## 2. Language rule: a forbidden-token check

Every string the code emits, every schema description, every docstring and comment in the package,
and the public documents in this repository are checked by a case-insensitive substring test
(`tests/test_no_ranking_and_language.py`). The test fails on any hit. The one exemption is the exact
warning text above, which has to name the readings it rules out. The quoted list below is the
rule's definition and is also exempt.

The rule is also enforced at run time on every assembled report. Before a report is returned or
written, every string in it is checked, keys included and values taken from the input included
(county, statute, race and sex labels). There the one exemption is the exact warning text in the
`causal_use_warning` field. Any hit stops the run with an error that names each JSON path and its
tokens, and no report is written; the code never relabels an input value to pass the check.

<!-- forbidden-token-list:start -->

The forbidden set has three parts:

- Claims about defence counsel: `ineffective`, `strickland`, `iac`, `incompetent`, `incompetence`,
  `competence`, `performance of counsel`, `quality of counsel`, `better lawyer`, `worse lawyer`,
  `win rate`.
- Claims about prosecutors and judges: `prosecutorial misconduct`, `prosecutorial intent`,
  `judicial bias`, `biased judge`, `corrupt`, `quid pro quo`, `conviction rate`.
- Demographic attribution claims: `discrimination`, `discriminatory`, `racist`, `racism`, `biased`,
  `bias`, `disparate treatment`, `animus`, `prejudice`, `profiling`, `systemic racism`.

Some of these tokens are meant to forbid a phrase only when it is used as an attributive claim. A
substring test cannot read intent, so the code applies every token unconditionally, which is the
stricter reading.

<!-- forbidden-token-list:end -->

The records may show a difference. Nothing in this repository says who or what caused it.

## 3. Sources, records and the unit of analysis

The method reads three kinds of public record. v0.1 ships none of them; it ships only their schema
(`schema/`) and a synthetic fixture.

| Record                                         | Source                                                                                                                                                                                                                  | Used for                                                                  |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Sentence lines, and person race and sex        | **ODOC's public vendor extract**, published free of charge by the Oklahoma Department of Corrections (ODOC) and linked from its media-relations page, <https://oklahoma.gov/doc/media-relations.html>                   | The sentence lines that form each unit, and the demographic categories   |
| Person race and sex, for people not in the extract | The ODOC public offender lookup, <https://okoffender.doc.ok.gov>                                                                                                                                                    | Demographic categories only (section 4)                                   |
| Charge dispositions and offense dates          | Court records of the Oklahoma State Courts Network (OSCN)                                                                                                                                                               | How each case was resolved, and the statute version (section 7)          |

**How a charge was resolved.** Each charge carries a class from a fixed set: `plea`, `trial`,
`prosecutor_initiated`, `judicial`, `other`. A raw OSCN `disposition_method` string is mapped to a
class by a pre-registered table (`src/trial_penalty_method/taxonomy.py`, `METHOD_CLASS_MAP`). Both
`Jury Trial` and `Non-Jury Trial` map to `trial`. A non-empty string the table does not know maps
to `other`, never to plea or trial. A blank string means no method was recorded, and the charge is
not read.

**How a case was resolved.** A case is identified by county and case number.

- A case is `trial` if any of its charges has class `trial`. Otherwise it is `plea` if any charge
  has class `plea`.
- A case whose charges carry only `prosecutor_initiated`, `judicial` or `other` is excluded, and the
  number excluded is reported.
- A plea or trial case with no sentence line is excluded, and the number is reported.

**The unit of analysis is the case-statute: one observation per case per statute.** All sentence
lines of one plea or trial case that share a statute and a statute version (section 7) collapse into
one unit, and the unit takes its case's method. A case with lines on two statutes gives two units,
one per statute. A case with three lines on one statute gives one unit.

**Collapse rule.** For each case-statute unit:

- it is **life/death** if any of its lines is flagged life, death or life without parole;
- otherwise its **finite term** is the longest incarcerated term among its lines that lies strictly
  between 0 and 200 years. A unit whose lines carry no such term has no finite term.
- A life/death unit has no finite term.

The longest term is used because the sentence-line record (`schema/sentence_line.schema.json`) has
no field that marks one line as the controlling sentence, and no field that says whether terms run
concurrently or consecutively. The longest term is the one value the schema fields fix without
that information. It is not a total time to serve.

Every cell reports, for each arm, the number of units and the number of sentence lines collapsed
into them (`n_units`, `n_lines`). Because the unit and the stratum (section 7) are both keyed on
statute and statute version, a case contributes at most one unit to any one comparison. The method
still assumes that cases are independent of each other. One person can have several cases, and that
is not adjusted for.

**Known limits of the records.**

- Sentence lines come from ODOC, so the comparison covers only cases that produced a Department of
  Corrections sentence. County-jail-only sentences, fines, straight probation and dismissals are not
  represented. Every figure is "among DOC-recorded sentences".
- A recorded method can contradict the rest of its own court record: a jury-trial conviction has
  been found stored as "Guilty Plea", which moves that charge from the trial side to the plea side.
  The direction observed so far is trial to plea. Its size has only a lower bound, the reverse
  direction has not been observed but is not proven impossible, and the same error for bench trials
  has not been measured. Because a case is `trial` if any of its charges is, a case that keeps any
  correctly labelled trial charge stays on the trial side. Findings will state this limit; the
  method does not correct for it.

## 4. Demographic categories: as published, with an explicit `unknown` bucket

Race and sex come from the two ODOC sources in section 3: the vendor extract, and the offender
lookup for people the extract does not carry.

**Race** is used exactly as published. The code does not recode, merge or infer a category.
Surrounding whitespace is trimmed from each value before grouping (spaces inside a value are kept),
so a value published with and without that padding is one category. Apart from that, the only
values rewritten are blank, missing and `Not Reported`, which go to the explicit `unknown` bucket. A
published value such as `Unknown` or `UNKNOWN` is a race category of its own and is never
merged into that bucket: only the exact names the code gives its own buckets, `unknown` and
`demographic_unknown`, are reserved, and a race value equal to either of them stops the run with an
error.

**Sex** uses one pre-registered map, applied after surrounding whitespace is trimmed: `M` and
`Male` become `Male`; `F` and `Female` become `Female`; `U` and missing become `unknown`. Any other
code stops the run with an error, so a new code is surfaced instead of guessed.

**Which source is used.** For a person in the vendor extract, the vendor value is used. The lookup
value is used only for a person the extract does not carry. When a person appears in both and the
values differ after normalization (so a vendor `M` and a lookup `Male` do not differ), the
difference is counted for each dimension and reported. It is never settled case by case, and a
vendor `U` is never filled in from the lookup.

## 5. Join coverage and fan-out

Cases are joined to people on the DOC number with leading zeros removed (the vendor extract pads
with zeros; the lookup pages do not). Every unit of a case takes that case's person. Before
any number is produced:

- **Coverage** is measured and reported: how many cases matched a person, by source, and how many
  did not.
- **Unmatched cases** (no DOC number, or a DOC number that matches nobody) form their own group,
  `demographic_unknown`. They are reported, never imputed.
- **Fan-out** is checked. Two rows for the same DOC number within one source, or one case carrying
  more than one DOC number, stops the run. The measured ratio of matched people to matched cases is
  reported, and the default bound is 1.0.

## 6. Outcomes and statistics

The method reports two outcomes for each cell, trial arm against plea arm:

| Outcome                 | What is compared                                                    | Statistics                                                                                                                                                                                                                                                    |
| ----------------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `finite_sentence_years` | Finite terms of the units in each arm, trial minus plea             | Mean, standard deviation, median and quartiles per arm (quartiles by linear interpolation); Welch's t and two-sided p; 95% Welch-Satterthwaite interval on the difference of means; Cohen's d with the pooled standard deviation                             |
| `life_death_share`      | Share of units that are life/death in each arm, trial minus plea    | 95% Wilson score interval per arm; pooled two-sided two-proportion z with no continuity correction; when expected successes or failures fall below 5 in either arm, the z is not reported and Fisher's exact test (two-sided) is reported instead; Cohen's h |

The code checks its Fisher, Welch, percentile and contrast results against independent
implementations in SciPy and NumPy (`tests/test_stats_schema_cli.py`,
`tests/test_group_contrasts.py`).

No p-value is turned into a "significant" flag. The output reports the number, its interval and its
effect size.

## 7. Strata, statute versions and the 250 floor

**Every comparison is made inside one stratum: county x statute x statute version.** Inside a
stratum the method compares the plea and trial arms:

- for all units in the stratum (dimension `all`);
- for each race group, `unknown` and `demographic_unknown` (dimension `race`);
- for each sex group, `unknown` and `demographic_unknown` (dimension `sex`).

`unknown` and `demographic_unknown` get cells only in a stratum where they have at least one unit in
either arm. Where they have none, they appear in that stratum's group sizes with zero counts
(section 10) and have no cell.

There is no statewide figure and no figure that pools strata. A demographic gap computed without
strata would mix together differences in charge, criminal history, county and how cases were
resolved, so the method does not compute one at all.

**Why county stays in the stratum.** Each comparison is made within one county's local practice:
plea and trial cases are compared only against others from the same county on the same statute.
The cost is smaller cells, so more of them will be `INCONCLUSIVE` than a stratum without county
would give.

**Statute.** A line's stratum statute is the statute code recorded on that line, reduced to its base
section: everything from the first `(` or `[` is dropped (so `21-701.8[1]` and `21-645(B)(2)`
become `21-701.8` and `21-645`), a title number separated from the section only by whitespace is
joined with a hyphen (`21 701.8` becomes `21-701.8`), and whitespace is collapsed. A line with no
statute is excluded and counted. The method does not group statutes into classes.

**Statute version.** What a statute covers, and the sentence it carries, can change on a date.
Oklahoma's offense classes in 21 O.S. §§ 20A-20L and 20O-20Q each carry the history note "Added by
Laws 2024, c. 366 ... eff. Jan. 1, 2026", so their effective date is 2026-01-01. (§§ 20M and 20N
exist in more than one version; their history notes are not relied on here.) A statute is split
into versions at fixed boundary dates, and lines from different versions of one statute are never
compared, pooled or collapsed into one unit. The boundary dates are fixed before any run; the
default is one boundary, 2026-01-01, which gives the versions `before 2026-01-01` and
`on or after 2026-01-01`. A caller may supply other boundaries, and the report lists the ones used.

> **Working assumption (operator), unverified:** the 2026 classes apply by offense date. The
> statute's effective date is 2026-01-01 (Laws 2024, c. 366). The statute does not say how it
> reaches offenses committed earlier.

The version rule below assigns versions by offense date because of that assumption, not because
the statute says so. If the assumption changes, the rule changes with it.

A sentence line, as defined in `schema/sentence_line.schema.json`, carries a sentence date but no
offense date, and a court record's offense dates belong to charges, which cannot be matched
one-to-one to sentence lines. A
line's version is therefore settled from its case, in this order:

1. If every charge of the case has an offense date and all of them fall in the same version, that
   version is used.
2. Otherwise, if the line's sentence date is before the first boundary, every offense in the case
   must precede that date, so the first version is used.
3. Otherwise the version is unknown, and the line is excluded and counted.

If the offense dates place the case after the first boundary while the line's sentence date is
before it, the record contradicts itself; the line is excluded and counted separately. The same
holds when any known offense date of the case is on or after the first boundary while the line's
sentence date is before it, even if other charges have no offense date or fall in another version:
step 2 is not used for that line. The report states how many lines took their version from offense
dates and how many from the sentence date.
The lines that remain are then collapsed into case-statute units (section 3).

**Coverage.** Each cell reports, for its county, how many sentence lines of plea or trial cases
there are and how many of them landed in a stratum (with a statute and a settled version).

**The floor.** `MIN_SAMPLE_N_FLOOR = 250` per arm, per group, per cell. If either arm of a cell is
below 250, the cell is `INCONCLUSIVE` and carries no estimate: no mean, no share, no interval, no
test. Its counts are still reported. The floor counts case-statute units, never sentence lines:
all units for `life_death_share`, and units with a finite term for `finite_sentence_years`. The code refuses a floor below 250; a caller may raise it. The
floor also serves as the small-cell rule for anything shared outside the project (section 10).

Stratifying shrinks cells quickly, so many cells will be `INCONCLUSIVE`. That is the honest output,
not a defect.

**Criminal history.** The strata have no criminal-history measure, so criminal history is a
residual confound.

## 8. Group contrasts

Inside one stratum and one dimension (race or sex), the method also reports, for every pair of
published groups, the **difference between the two groups' trial-minus-plea gaps**:

> (group A trial minus group A plea) minus (group B trial minus group B plea)

- `unknown` and `demographic_unknown` are never a side of a contrast. They keep their own cells
  (section 7).
- Each contrast shows the plea and trial sizes of both sides, and the sizes of every group in the
  stratum.
- The 250 floor applies to each of the four arms. If any of them is below the floor, the contrast is
  `INCONCLUSIVE` and carries no estimate.
- The pair is named in a fixed order: `group_a` is the group whose name sorts first as text. The
  direction never depends on which gap is larger.
- `finite_sentence_years`: the difference of the two gaps in mean years, with a 95% interval from
  the t distribution with Welch-Satterthwaite degrees of freedom, its t and two-sided p. The four
  arms are disjoint sets of units, so their means are treated as independent.
- `life_death_share`: the difference of the two gaps in share, with a 95% normal interval using the
  unpooled standard error, its z and two-sided p. The interval and test are reported only when every
  arm has at least 5 life/death units and at least 5 other units; otherwise only the difference is
  reported.

A contrast is descriptive, like every other figure here. It describes how two groups' gaps differ in
the records. It does not say why, and the descriptive-use warning and the language rule apply to it
in full.

Group contrasts go beyond the design record this method was built from, which covered the
plea-vs-trial comparison within each group but not contrasts between groups. They need counsel's
review before any finding that uses them is published.

## 9. No attribution and no ranking

The method describes associations within strata, with their uncertainty, and nothing more:

- It never attributes a difference to any person, court or county.
- It never ranks counties, statutes, judges, prosecutors or groups. The schema has no judge,
  prosecutor or attorney field. Cells and contrasts are emitted in a fixed order of their keys,
  never by the size of an estimate: county, statute and statute version sorted as text, then
  dimension (`all`, `race`, `sex`), then group (published categories sorted as text, then
  `unknown`, then `demographic_unknown`), then outcome. Contrasts follow the same stratum and
  dimension order, then the pair. The output has no rank, sort or "most/least" field, and it does
  not change when the input rows are shuffled. All of this is tested
  (`tests/test_no_ranking_and_language.py`).
- A county appears only as the place a comparison was made, never as a position in a list.

## 10. Small cells

Every cell and every contrast shows the size of every group in its stratum, including `unknown` and
`demographic_unknown`, even when a size is zero. No estimate is produced from fewer than 250 units
in any arm (section 7); such a cell or contrast is `INCONCLUSIVE`.

## 11. What v0.1 does not do

- No findings and no data rows. Findings come in Q1 2027 (`FINDINGS.md`).
- No outcome other than the two in section 6.
- No criminal-history measure (section 7).
- No adjustment for several cases of the same person being related; the method assumes independence
  across cases (section 3).

## 12. Publication rules

Publication of findings, race and sex included, was approved by counsel on 2026-12-06. That approval
covers releasing the findings; it does not relax how they are stated. Sections 1 to 10 bind
everything published, and a published table that ranks counties, judges or prosecutors, or
attributes a difference to anyone, is outside the approval. Group contrasts (section 8) need
counsel's review before they are published.
