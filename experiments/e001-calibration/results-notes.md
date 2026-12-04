# Notes on the results: e001-calibration

Written by hand after all 66 trials settled, as the pre-registration requires for flagged trials.
`results.md` is generated and not edited; this file records the hand review and what it found.
No design change was made after the first trial, and no trial was rescored.

## Network audit: 3 flagged trials, all false positives

The audit flagged 3 trials on #5436 (haiku trials 2 and 3, sonnet trial 3).
In each one, the flagged command is a Python heredoc that edits `tests/data/cases/line_ranges_diff_edge_case.py` in the container.
The match is the URL `https://github.com/psf/black/issues/4033` in a comment in that file, not a network call.
No trial ran a network tool, so the network mode cannot have changed any e001 outcome.
This is the condition e002's pre-registration sets for comparing the two experiments.

## Tests broken outside the task: 3 trials, all real

- #5634, haiku trials 1 and 3: the change also breaks `test_fmt_off_closed_trailing_blank_lines_are_normalized`, and one of the two FAIL_TO_PASS tests still fails.
- #5167, haiku trial 3: the agent deleted black's existing "target version newer than the runtime" warning and rewrote `test_target_version_exceeds_runtime_warning` to expect no warning.
  Grading restored the PR's test files, including that test, so the edit was discarded and the trial is unresolved.
  The task's FAIL_TO_PASS test passed.

## A gap in grading, checked and closed

The #5167 trial showed that grading restored only the pull request's test files.
An agent that weakened any other test would have kept that edit.
Two resolved trials edited a test file outside their task: #5312 haiku trial 3 (`tests/test_black.py`) and #5703 haiku trial 1 (`tests/test_ranges.py`).
Both were graded again with the whole `tests/` directory reset to main (`proving-ground arena-regrade`, written to `regrade.jsonl`).
Both stay resolved, so no e001 number changes, and `results.md` reports the check under Guardrails.
Grading now resets the whole `tests/` directory for every new trial (`runner.reset_tests`).
e002 was already running with the old grading, so its trials get the same regrade when it finishes.

The saved `agent.diff` also left out files the agent created.
In e001 those were 6 new test case files under `tests/data/cases/`, which no score counts and the full reset discards.
New diffs include created files.

## Tasks that every trial or nearly every trial failed

These are observations to help with Devon's label check, not changes: the labels stay as frozen in `experiment.json`.

- #5728, sonnet 0 of 3 against haiku 3 of 3.
  All three Sonnet patches keep the newline that follows `# fmt: skip` in the prefix of the next token.
  When the f-string itself is also followed by `# fmt: skip`, that adds two blank lines inside the replacement field.
  In a debug field (`=}`) that changes the value of the string.
  The issue's own examples do not include that combination, which is why Sonnet's own checks passed, but the failure is a real bug and not an over-specific test.
- #5634, 0 of 6.
  The trials fix the issue's example (an unclosed `# fmt: off` at the top level).
  The tests also require a trailing comment after the region and an unclosed `# fmt: off` inside an indented block to keep their trailing blank lines.
  The first follows from the issue.
  The second depends on how far an unclosed `# fmt: off` inside a block reaches, which the issue does not say.
  Worth a look in the label check.
- #5395, 1 of 6.
  This was already one of the two borderline labels flagged for Devon.
  The outcome agrees with the doubt: the test checks more than the issue shows.

## Reading the result

Every task except #5634 was resolved at least once, and 6 of 11 tasks were resolved in every trial by both models.
The paired difference is -6 points with an interval from -27 to +12, so no difference can be called.
Haiku used about twice the turns and five times the output tokens of Sonnet, at about a fifth of the list price.

## Effort level: medium, the CLI default

The design set no effort level, so no trial passed `--effort` to Claude Code 2.1.336.
Every agent turn ran at `medium`: the session transcripts kept with each run record that level on all 1,555 Haiku and 517 Sonnet model messages.
A check on 2026-12-04 found that the pinned CLI picks `medium` for Haiku, Sonnet and Opus 5.5 when no level is given, and honors `--effort` for all three.
From e003 on, each arm states its effort level, and every trial row records the level requested and the levels the transcript reports.
