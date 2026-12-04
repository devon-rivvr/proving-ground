# Spike: a better task statement judge

## Question

The `spec-v2` judge labels each hidden test unit specified or not specified by the issue.
On both black packs it agrees with the reviewed labels on about 4 units in 5, and it errs in both directions.
Can it do better if it sees what the reviewers used to settle their disagreements?

## What the reviewers had that the judge did not

Most of the settled disagreements on the black-at-merge pack turned on one of two things:

- **What fails before the fix.**
  A formatter data file can hold dozens of cases, most of which already pass before the fix.
  The judge objected to cases that are not part of the change.
- **The code.**
  Where a message is built, what blackd returns, whether a string or a function already exists.
  The judge sees only the issue and the test, so it guessed.

## Candidates

- `spec-v3`: `spec-v2` plus each test's failure on the pre-fix code, with the hidden tests in place (`proving_ground.taskpack.evidence`).
  For a formatter test that is the expected-against-actual diff; for other tests, the failing assertion.
- `spec-v4`: `spec-v3` plus read-only access to the pre-fix repository (Read, Grep and Glob), and an instruction to check every claim about the code its decision depends on.

## Method

`run.py` splits the pack's 79 valid tasks once, by a fixed seed, into a dev half (40 tasks, 112 units) and a test half (39 tasks, 52 units).
The truth for a unit is its reviewed label: a person's decision where Devon made one, otherwise Claude's settlement of the blind review.
Prompts were changed only after looking at dev results; the test half is judged once, at the end.

## Dev results

| Judge | Units agreeing (of 112) | Kappa | Tasks agreeing (of 40) |
| --- | --- | --- | --- |
| `spec-v2` (stored labels) | 92 | 0.55 | 31 |
| `spec-v3` | 96 | 0.65 | 32 |
| `spec-v4` | 98 | 0.69 | 32 |

`spec-v4`'s remaining dev errors are mostly borderline calls on which the reviewers themselves split, such as whether an issue that shows the lowercase message `cannot parse:` asks for the library's exception text to change too (#5237).
Tuning stopped there, to avoid fitting the prompt to the dev half.

## Test evaluation, fixed before it runs

- Run `spec-v2`, `spec-v3` and `spec-v4` once each on the 39 test tasks.
  `spec-v2` is rerun rather than read from the task files, so all three are judged under the same conditions.
- Primary measure: units agreeing with the reviewed labels.
  The comparison is `spec-v4` against `spec-v2`: the difference in per-task unit agreement (the share of each task's units judged right), averaged over tasks, with a 95% percentile bootstrap interval over tasks (10,000 resamples, seed 20261204).
- Secondary: kappa, tasks whose full-specification verdict agrees, unfair tasks let in and fair tasks kept out, and the judge's time per unit.
- Decision: `spec-v4` becomes the default if the interval lies above zero.
  If it includes zero, `spec-v2` stays the default, and the result is reported as no detectable improvement on this many tasks.
- Either way the judge stays a first pass: every pack still gets a person's or a blind review of its labels.

## Test results

39 tasks, 52 units, each judge run once.

| Judge | Units agreeing (of 52) | Kappa | Tasks agreeing (of 39) | Unfair tasks let in | Fair tasks kept out |
| --- | --- | --- | --- | --- | --- |
| `spec-v2` (rerun) | 38 (73%) | 0.45 | 31 | 4 | 4 |
| `spec-v3` | 43 (83%) | 0.65 | 35 | 2 | 2 |
| `spec-v4` | 42 (81%) | 0.60 | 36 | 3 | 0 |

- `spec-v4` minus `spec-v2`, per-task unit agreement: +11.5 points, 95% interval +1.3 to +23.1.
  The interval lies above zero, so by the rule fixed above `spec-v4` becomes the default judge.
- `spec-v4` minus `spec-v3`: +2.4 points, 95% interval -4.5 to +10.9.
  Reading the code adds nothing detectable on this many tasks; the failure before the fix does the work.
  `spec-v3` is cheaper, since it needs no tool calls, and would be the choice if judging cost ever matters.
- `spec-v2`'s stored labels scored 41 of 52 against 38 for its rerun: the same prompt varies by a few units from run to run, which is why the comparison uses an interval rather than raw counts.
- The judge's time per unit was not recorded, though the plan above listed it.

## What changes

- `spec-v4` is the default for new packs (`PROMPT_VERSION`).
- Existing task files keep the labels they were judged with; each records its `prompt_version`.
- Reviews still decide: at about 4 units in 5, the judge remains a first pass, now with fewer fair tasks wrongly kept out.
