# Notes on the results: e002-unspecified

Written by hand; `results.md` and `comparison-with-e001-calibration.md` are generated.

## Changes after the first trial

- `comparison-with-e001-calibration.md` now states how many trials each experiment had settled, and applies the decision rule from the pre-registration to each model in words, with the caveats the pre-registration lists.
  The numbers and intervals are computed exactly as before; only these sentences were added.
- Grading changed for future experiments while e002 was running: it now resets the whole `tests/` directory, where it used to restore only the pull request's test files.
  The running batch had already loaded the old code, so every e002 trial was graded the old way.
  After the batch, `proving-ground arena-regrade e002-unspecified` grades again each trial that edited a test outside its task, and `results.md` reports whether any outcome would change.
- After the batch, the regrade found 2 trials whose outcome changes (below).
  The reports now score every regraded trial with its strict outcome (`regrade.scored_rows`), in e002's `results.md`, in e001's and in the comparison.
  This is not a new rule: the pre-registered metric already says a resolved trial keeps passing every test that passes on main, and main's tests are the ones before the agent's edits.
  The old grading applied that rule wrongly whenever the agent edited a test outside its task.
  `trials.jsonl` is append-only and keeps the outcome first recorded; e001's numbers do not change.

## Regrade: 17 trials edited another test, 2 outcomes change

- #5669, haiku trials 1 and 3, were recorded as resolved.
  Both rewrote the expected output in `tests/data/cases/import_spacing.py` so that a long `from ... import (X,)` stays on one line past the line length.
  With main's version of that file, `test_simple_format[import_spacing]` fails, so both trials are unresolved.
  This changes Haiku's resolve rate from 31% to 27%, and the paired difference from -4 points to 0.
- 9 other regraded trials were already unresolved and stay so, but they hid broken tests the same way: with main's tests, they also break tests outside the task.
  That is why "Trials that broke tests outside the task" went from 9 to 18.
- All 6 trials of #5660, both models, rewrote the expected output of the same 3 test data files (`comments_in_blocks`, `comments_in_double_parens`, `function_trailing_comma`).
  Those 3 files test black's stable style.
  The real pull request changed only the preview style (black's policy is that style changes go through preview first) and touched no existing test case.
  Every trial changed the stable style, including the 3 that also added a preview feature, and none passed the pull request's preview test.
  The issue (from 2018) does not mention preview, and the repro check found no difference on today's code.
  This is consistent with the not specified label and is evidence for Devon's label check, not a relabel.

## Network audit: 5 flagged trials, none fetched anything

- 4 are false positives: the flagged command is a heredoc that writes source or a test case containing a `https://github.com/psf/black/issues/...` URL (#5259 haiku t3 and sonnet t3, #5660 haiku t1 and t3).
- #5475 haiku trial 3 ran `pip install -e . --no-deps`.
  The install failed: the next command in the same call shows black cannot import `_black_version`, the file the build step writes.
  Under `api_only` only the model API is reachable, so the build backend could not be downloaded.
  Nothing was fetched, so the trial stays resolved under the pre-registered rule.

## Reading the result

- Paired, on e002's own 16 tasks: Haiku and Sonnet both resolve 27%, a difference of 0 points (95% interval -8 to +10).
  No difference can be called.
- Hypothesis 2 (task level): both models resolve fewer e002 tasks than e001 tasks, Haiku by 46 points (95% interval -74 to -14) and Sonnet by 40 (-70 to -5).
  Under the decision rule it is supported for both models.
- Hypothesis 1 (test level): specified units pass 81% (Haiku) and 69% (Sonnet) of the time, not specified units 30% and 32%.
  The pre-registration requires the test level before the label is called the cause, and it points the same way.
  The specified units still come mostly from e001's tasks, so difficulty is not fully separated from the label.
- 10 of the 16 tasks were resolved by no trial of either model; in e001 only 1 of 11 was.
- Haiku again used about twice the turns (22 against 12 median) and four times the output tokens, at about a fifth of Sonnet's list-price estimate ($1.01 against $5.69 for 48 trials).

## Exploratory, not pre-registered: the repro check against outcomes

The repro check ran after the batch had started and was not part of either pre-registration.
On e002's tasks, those whose issue example shows the bug were resolved in 12 of 36 trials (33%), the others in 14 of 60 (23%).
#5271, whose example no longer shows the bug, was still resolved in 5 of 6 trials, and #5748, with no example, in 6 of 6.
With 16 tasks this separates nothing, so the check stays a signal for review, as its docstring says.

## Effort level: medium, the CLI default

The design set no effort level, so no trial passed `--effort` to Claude Code 2.1.336.
Every agent turn ran at `medium`: the session transcripts kept with each run record that level on all 2,442 Haiku and 977 Sonnet model messages.
A check on 2026-12-04 found that the pinned CLI picks `medium` for Haiku, Sonnet and Opus 5.5 when no level is given, and honors `--effort` for all three.
From e003 on, each arm states its effort level, and every trial row records the level requested and the levels the transcript reports.
