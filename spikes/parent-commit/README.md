# Spike: building tasks at the pull request's own merge commit

## Question

The black pack builds every task by reversing a pull request on today's main.
50 of 82 candidates failed that way, almost all because a later change touched the same lines (49 after the builder fix below).
SWE-bench builds each task on the code as it was when the pull request merged instead.
How many of the 50 become valid tasks that way?

## Method

For each of the 50 pull requests, `run.py`:

1. checks out its merge commit and runs the whole suite there, which gives that commit's baseline of passing tests;
2. builds the task with the same builder and the same checks as the pack (reversal, no-op, oracle, leak, test ownership), using the merge commit as main.

The pack is not changed.
Each row of `results.json` records the result for one pull request.

## Result

48 of the 50 become valid tasks, all with a clean reversal and no three-way merge needed.
They carry 123 FAIL_TO_PASS tests: most have 1, and #5433 and #5690 have 28 and 27.
The other 2 (#5414 and #5450) have no test that fails without the fix: #5450 fixes a performance problem, and #5414's new test case formats the same before and after.

With this mode, the pack would have 75 valid tasks instead of 28: the 28 of today, assuming they also build at their merge commit, and 47 new ones (#5513 is valid both ways).

| Merged in | Pull requests | Valid at their merge commit |
| --- | --- | --- |
| 2026-06 to 2026-08 | 9 | 9 |
| 2026-09 | 8 | 7 |
| 2026-10 | 27 | 26 |
| 2026-11 and 2026-12 | 6 | 6 |

The suite takes a few seconds at every merge commit, with 464 to 731 passing tests.

## Two problems the spike found, and what was done

- **pytest version.**
  Merge commits from before black's #5632 (2026-10-27) read pytest's deprecated `config.inicfg` in `tests/optional.py`.
  black turns warnings into errors, so their suite crashes at start under the image's pytest 9.2.
  The first pass recorded those 43 pull requests as invalid, which was wrong.
  The spike now runs every suite in an image derived from the pack's that ignores only that warning (`PYTEST_ADDOPTS`), and records the setting on each row.
  A real parent-commit mode should instead install the pytest version of each commit's time, so that no warning setting differs from what black's own CI ran.
- **CRLF line endings.**
  #5513 still failed to reverse at its own merge commit.
  The builder read diffs in text mode, which drops the carriage returns of files with CRLF line endings, so the diff no longer applied.
  That was a bug in the builder, now fixed in `shell.py`, with tests.
  It had also wrongly excluded #5513 from the pack: it is valid on today's main too, and the pack now includes it.

## What a parent-commit mode would change

- Each task gets its own baseline (the merge commit's passing tests) and its own base commit.
  Today the runner and the grading use one baseline for the whole target, so they need to read the task's own.
- The test image needs a pytest that fits the commit's date, as above.
- An issue is as current at its pull request's merge commit as it can be, so later changes cannot make it stale.
  Built that way, #5271, #5521 and #5660 still do not reproduce: their examples already formatted the same before the fix merged (checked after the pack was built), so they stay flagged stale.
- All 75 tasks would need the task statement check: the judge, then a person's review of what it flags.

## Recommendation (Devon decides)

Build a second black pack with every candidate at its own merge commit, and keep the current pack frozen, as e001 and e002 used it.
The second pack has nearly three times as many tasks.
With the same assumed standard deviation (0.4), the planned MDE of a paired comparison falls from 21 points with 28 tasks to 13 points with 75.
Fewer tasks will be fully specified, so the headline set grows less than that.
It also keeps later changes from making issues stale, though issues that were already stale when the fix merged stay flagged.
