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

Pending.
