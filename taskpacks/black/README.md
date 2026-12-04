# Task pack: psf/black

Tasks mined from pull requests merged into [psf/black](https://github.com/psf/black) between 2026-06-01 and 2026-12-03.
Every task is built on black's main at `ed4f31b8` (see `baseline.json`).

## How the pack was built

A candidate is a merged pull request that changes `src/` and `tests/` and closes exactly one issue.
The issue is the task statement, because the pull request description usually explains the fix.

82 candidates became 27 valid tasks.

| Result | Count |
| --- | --- |
| Valid | 27 |
| The pull request no longer reverses on today's main, even with a three-way merge | 50 |
| Reversing it breaks tests that belong to other pull requests | 4 |
| None of its tests fail after reversal (notebook tests, which the suite skips without the Jupyter extras) | 1 |

25 valid tasks reversed cleanly and 3 needed a three-way merge; `details.reverse_mode` records which.
Most reversal failures are in October 2026, when many pull requests changed the same formatting code.

A test counts as one of the task's FAIL_TO_PASS tests only if it fails after the reversal and the pull request owns it.
It owns a test when it changed the test function, when the test is parametrized by a data file it changed, or when the test function names such a data file.
Any other test that breaks makes the task invalid.

## Task statement check

Each FAIL_TO_PASS test is labeled by a judge (`claude-haiku-5-5`, prompt `spec-v1`): would a competent engineer who reads only the issue pass it?
A task is fully specified when all of its tests are.

- 12 tasks are fully specified.
  They form the headline set.
- 15 tasks have at least one test the judge found not specified.
  They stay in the pack and are reported apart.
- Across 47 test units, 23 were labeled specified.

The judge was run twice on every unit and agreed with itself on 43 of 47 (91%).
The 4 units that changed label are the first to review:

- #5521 `preview_long_strings__small_line_length.py`
- #5568 `python315.py`
- #5634 `test_fmt_off_unclosed_trailing_blank_lines`
- #5787 `preview_long_strings__comparison_operand.py`

People review the labels on this first batch to check the judge.
`spec-review.md` lists every label with the judge's reasons, and `proving-ground label` records a reviewed decision in the task file.
A reviewed decision overrides the judge.

## Known limits

- The suite runs without the Jupyter extras, so notebook tasks cannot be built yet.
- All tasks come from one repository, and 10 of them from October 2026.
- All pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
  A model with a later cutoff needs tasks from after its cutoff.
