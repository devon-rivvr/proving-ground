# Pre-registration: e004-sqlglot-opus-sonnet

Written and committed before the first trial of this experiment.
The design is in `experiment.json`, and the analysis is the code in `proving_ground.arena` at the same commit.
Devon chose the comparison (Opus 5.5 against Sonnet 5.5 on sqlglot) on 2026-12-04.

## Purpose

e003 found that Opus 5.5 resolves more of black's headline tasks than Sonnet 5.5, by 12 points (97.5% interval +1 to +24), below its planned MDE of 21 points, so the call is fragile.
This experiment asks whether the difference holds on a second repository, tobymao/sqlglot, whose pack was built and reviewed the same way.

## Hypothesis

Opus 5.5 resolves more of sqlglot's headline tasks than Sonnet 5.5.

## Design

- Tasks: the 126 tasks of the sqlglot headline set on 2026-12-05: fully specified after blind review and not flagged stale (`experiment.json` lists them; [pack](../../taskpacks/sqlglot/README.md)).
  The pack was built from all 308 candidates in two batches (120, then 188), each reviewed the same way; 49 headline tasks come from the first batch and 77 from the second.
  Devon chose on 2026-12-04 to build and review the second batch before this experiment, so it could detect a difference the size of e003's.
  Each task starts from its pull request's merge commit with the fix reversed, in the environment pinned to its merge date.
  The unit labels the tasks were chosen by are frozen in `labels.json` with this file.
- Arms: `claude-sonnet-5-5` (the reference arm) and `claude-opus-5-5`.
- Effort: `medium` for both, passed as `--effort medium`, as in e003.
  Every trial row records the level requested and the levels the session transcript reports.
- Everything else as in e003: Claude Code 2.1.336, headless, the same prompt (with sqlglot's name and `CHANGELOG.md`), 60 turns at most, a 30-minute limit, WebFetch and WebSearch disabled, and network `api_only` (the agent container reaches only the model API, through an allowlist proxy).
- Trials: 3 per task and arm, 756 in all.
- Order: every (task, arm, trial) cell runs in one random order fixed by the seed, so both arms see the same conditions over time.
- Every trial starts from a fresh copy of the task workspace and a fresh Claude Code session.

### What differs from black, and why it does not favor an arm

- sqlglot ships `CLAUDE.md` and `AGENTS.md` (the same 17.7 KB text) at every merge commit, and the workspace includes them as it includes any repository file.
  Claude Code loads `CLAUDE.md` at the start of every session, for both arms: in the smoke trial below, the first request was about 7,000 tokens larger than in e003's Opus trials on black.
  Whether the file helps is a separate question (notebook idea 2), not this one.
- sqlglot's generated `sqlglot/_version.py` is missing from the workspace, as black's `_black_version.py` was, but here it only prints a warning (`Unable to set __version__`) and sqlglot imports and runs; the agent environment is not changed.
- The suite runs with four pytest workers, as in the pack's baselines.
- Grading counts only tests that pass at the task's merge commit, as for every pack: for #8874, four tests that its merge commit inherited broken from #8856 are not graded.
- For #7880 and #8709 the merged commit was amended on main after merging; the task, its hidden tests and its grading come from main's commit, as the pack README describes.

### Smoke trial

Before this file was committed, one trial ran Opus 5.5 at `--effort medium` with network `api_only` on sqlglot #7776, a task outside the headline set, to check the pipeline end to end; it is not part of the experiment.
It ran on the subscription (`apiKeySource: none`), its transcript reported `medium`, it ended normally and was graded (unresolved: it chose `TO_TIMESTAMP_TZ` where the hidden test expects the issue's `TO_TIMESTAMP`), and it took about 2 minutes including grading.
Separately, sqlglot imported and `tests/dialects/test_presto.py` passed inside that task's agent image with no network.

## Primary metric and analysis

- Primary metric: resolve rate, the mean over tasks of each task's share of resolved trials.
  A trial is resolved when every FAIL_TO_PASS test passes and every other test that passes at the task's base commit still passes.
- One comparison: Opus minus Sonnet, the mean per-task difference with a percentile bootstrap interval that resamples tasks (10,000 resamples, seeded).
  With one comparison, alpha is 0.05 and the interval is a 95% interval.
- Planned minimum detectable effect: 10 points, for 126 tasks, an assumed standard deviation of 0.4 for the per-task difference, alpha 0.05 and power 0.8.
  e003 observed a standard deviation of 0.32, which would give 8 points.
- e003's estimate, 12 points, is above both: if the true difference is 12 points, this experiment detects it with a probability of about 0.92 (sd 0.4) to 0.99 (sd 0.32).
  With the 49 tasks of the first batch alone, that probability was 0.56 to 0.75.

## Decision rule

- A difference is called only if its 95% interval excludes zero.
- The hypothesis is supported if the Opus minus Sonnet interval lies above zero.
- If the interval includes zero, the report says no difference can be called and states the MDE; it does not say the arms are equal.
- A called difference smaller than the planned MDE is reported as fragile.
- The verdict in `results.md` is produced by the code from the trials table; nothing is ranked by hand.
- The result is read together with e003's only in words in `results-notes.md`: the two experiments use different tasks, so their trials are not pooled and no combined test is run.

## Guardrails

As in e003:

- Infrastructure failures are retried up to 2 times; a cell that still fails is excluded and reported.
  If more than 10% of attempts are infrastructure failures, the results are reported as unreliable.
- Every trial must report `apiKeySource: none`, meaning the subscription and never an API key.
- Every transcript is audited for network commands, and flagged trials are reviewed by hand before results are reported.
  The flag matches commands that run a fetching tool (changed after e003, on 2026-12-04; on e001 to e003 it flags exactly the attempts their hand reviews found real), and the tool calls of unflagged trials are also searched for fetch commands before results are reported.
- Grading resets the whole tests folder for every trial, so no edit to a test can count.
- Every trial must report the requested effort level and no other in its transcript; a trial that does not is reported.
- Trials that pass every FAIL_TO_PASS test but break another test are graded again in a fresh workspace before results are reported (`arena-recheck`, as after e003), and the report states how many failed the same way and lists any that did not.

## Secondary measures

Reported per arm, without tests: median turns, model time, wall time, output tokens, the list-price estimate that Claude Code computes (not billed), the share of the subscription windows used, and the number of failed trials that passed every FAIL_TO_PASS test but broke another test.
The observed spread of per-task differences is reported, to plan the next experiment's size.

## Stopping and budget

- The batch pauses when a trial reports the 5-hour window above 60%, until the window resets.
- The batch stops when a trial reports the 7-day window above 40%, and resumes (`arena-run` continues where it stopped) after the window resets; the analysis waits until every cell has settled.
  Each trial row records the 7-day reset time, so a resumed batch can tell that an earlier reading no longer applies (added on 2026-12-05, after a check found that a resumed batch would have stopped again at once).
  e003 moved the 7-day window from 2% to 8% for 325 trials, about 0.1 points per dollar of Claude Code's list-price estimate; its trials averaged $0.41 for Opus and $0.12 for Sonnet, so this experiment's 756 trials should use about 20 points (15 to 25) on sqlglot.
  The window was at 8% at 04:31 UTC on 2026-12-05 (the smoke trial) and resets on 2026-12-08 at 17:00 UTC, so the batch should finish within one window.
- Any refusal by the rate limiter stops the batch.
- At e003's pace (about 2.5 minutes per trial, one at a time) the batch takes about 28 to 36 hours, plus any pauses.

## Changes after this point

- If a task statement label changes after the first trial, the primary analysis stays on the tasks frozen here, and the changed set is reported as a sensitivity analysis.
- Any other change to the design after the first trial is recorded in `results-notes.md` with its reason, and the affected trials are reported apart.
