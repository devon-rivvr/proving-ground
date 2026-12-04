# Task pack: psf/black

Tasks mined from pull requests merged into [psf/black](https://github.com/psf/black) between 2026-06-01 and 2026-12-03.
Every task is built on black's main at `ed4f31b8` (see `baseline.json`).

## How the pack was built

A candidate is a merged pull request that changes `src/` and `tests/` and closes exactly one issue.
The issue is the task statement, because the pull request description usually explains the fix.

82 candidates became 28 valid tasks.

| Result | Count |
| --- | --- |
| Valid | 28 |
| The pull request no longer reverses on today's main, even with a three-way merge | 49 |
| Reversing it breaks tests that belong to other pull requests | 4 |
| None of its tests fail after reversal (notebook tests, which the suite skips without the Jupyter extras) | 1 |

26 valid tasks reversed cleanly and 2 needed a three-way merge; `details.reverse_mode` records which.
#5513 was first counted as a reversal failure.
The builder had read the pull request's diff in text mode, which drops the carriage returns of a file with CRLF line endings, so the diff no longer applied.
With the diff kept byte for byte, #5513 reverses cleanly and is valid, with 4 FAIL_TO_PASS tests.
It joined the pack after the first-batch review below: the `spec-v2` judge labels its 3 units not specified (its tests pin error messages the issue does not give), and no person has reviewed them yet.
Most reversal failures are in October 2026, when many pull requests changed the same formatting code.

A test counts as one of the task's FAIL_TO_PASS tests only if it fails after the reversal and the pull request owns it.
It owns a test when it changed the test function, when the test is parametrized by a data file it changed, or when the test function names such a data file.
Any other test that breaks makes the task invalid.

## Task statement check

Each FAIL_TO_PASS test is labeled by a judge (`claude-haiku-5-5`, prompt `spec-v1`): would a competent engineer who reads only the issue pass it?
A task is fully specified when all of its tests are.

The judge was run twice on every unit and agreed with itself on 43 of 47 (91%).

### First-batch review (2026-12-04)

Four blind reviewers (Claude agents) labeled all 47 units without seeing the judge's labels or the original fix.
They could read the pre-fix code.
They agreed with the judge on 36 units.
Claude then settled each of the 11 disagreements by checking the claims against the code, and recorded every decision in the task files (`spec.review`).

After review:

- 11 tasks are fully specified and form the headline set: #5167, #5244, #5312, #5395, #5436, #5471, #5568, #5634, #5703, #5728 and #5777.
- 16 tasks have at least one test that is not specified.
  They stay in the pack and are reported apart.
- The judge's label held for 38 of 47 units (81%), and its task verdict for 22 of 27 tasks.
  It let 3 unfair tasks into the headline set (#5427, #5521, #5542) and kept 2 fair ones out (#5395, #5568).

What the judge gets wrong, and what to change in `spec-v2`:

- It sees the whole test file, so it cannot tell what the pull request added from what was already there.
  On #5568 it objected to lazy-import syntax that black supported long before the fix.
  The judge should see the pull request's change to each test, not only the final file.
- It does not check that the issue still reproduces.
  On #5271 the issue's example already formats correctly on the pre-fix code, because later changes fixed that path.
  Reversing a pull request onto today's code can make an old issue stale, so the task builder should run the issue's example when it has one.

### Judge changes after the review

`spec-v2` adds the pull request's diff of each test and data file to the judge's input, and tells the judge that content outside the diff is not a requirement.
Scored against the reviewed labels (in-sample: the same units shaped the change, so a fresh batch must confirm it):

| Judge | Units matching the review | Task verdicts right | Unfair tasks let in | Fair tasks kept out |
| --- | --- | --- | --- | --- |
| Haiku 5.5, spec-v1 | 38 of 47 | 22 of 27 | 3 | 2 |
| Haiku 5.5, spec-v2 | 41 of 47 | 24 of 27 | 2 | 1 |
| Sonnet 5.5, spec-v2 | 41 of 47 | 25 of 27 | 2 | 0 |

A gap of one task is within the judge's own run-to-run noise, so Haiku stays the judge.
Every judge missed #5542, whose test asserts an `Aborting...` message the issue never mentions.

A deterministic check now backs the judge: strings the pull request added to a test function that appear neither in the issue nor in the pre-fix source (`new_strings`).
A unit the judge calls specified but that pins such strings is listed in `needs_review` and goes to a person.
On this batch the check flags 4 units, and the review found all 4 not specified, including #5542.

The labels in this pack stay as reviewed; `spec-v2` and the check apply to the next batch.

Units flagged for Devon to check: #5395 and #5427 (borderline calls), #5634 (every e001 trial failed), and #5271, #5521 and #5660 (stale or probably stale issues).
[`label-check.md`](label-check.md) gives the evidence for each, with a recommendation.

Devon's check (2026-12-04) accepted every recommendation, recorded with `label` and `mark-stale`:

- #5395 and the second unit of #5634 are now not specified; every other flagged label stays.
- #5271, #5521 and #5660 are marked stale (`details.stale_issue`), and a stale task is never in the headline set.
- The headline set for new experiments is 9 tasks: #5167, #5244, #5312, #5436, #5471, #5568, #5703, #5728 and #5777.
  e001 and e002 keep the labels frozen in their `experiment.json`.
`spec-review.md` lists every label with the judge's reasons and the review notes.

## Issue reproduction check

`proving-ground repro` asks whether the issue's own example still shows the bug on the task's starting code (stored in each task as `details.issue_repro`).
It runs every Python code block in the issue with the pre-fix tree and with main, in a container with no network.
A block that imports black runs as a script; any other block is formatted twice, with the options the issue mentions, with and without the preview and unstable styles, and with and without `--fast`.
The two trees differ only by the pull request, so any difference comes from the fix.
It does not say which behavior is right, and it is information for review, not a gate.

On the 28 valid tasks:

- 16 show the bug.
- 4 have no Python code block: #5427, #5542, #5637, #5748.
- 8 show no difference:
  - #5271: the issue is stale; the review found this by hand.
  - #5521 and #5660: issues from 2022 and 2018 whose examples format the same before and after the fix; probably stale.
  - #5259, #5471, #5475, #5513, #5785: bugs that a code block cannot show (an example written as a diff, a path and configuration bug, a performance bug, a bug that needs a long temporary directory, a configuration file bug).

#5521 and #5660 are already in the not fully specified set.
Whether a task whose issue does not reproduce should leave the pack, or be labeled not specified, is a decision for Devon.

## Known limits

- The suite runs without the Jupyter extras, so notebook tasks cannot be built yet.
- All tasks come from one repository, and 10 of them from October 2026.
- All pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
  A model with a later cutoff needs tasks from after its cutoff.
