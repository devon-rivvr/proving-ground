# Pre-registration: e003-three-models

Written and committed before the first trial of this experiment.
The design is in `experiment.json`, and the analysis is the code in `proving_ground.arena` at the same commit.
Devon chose the arms and the effort level (all three at medium) on 2026-12-04.

## Purpose

e001 and e002 found no difference between Haiku 5.5 and Sonnet 5.5, but with 11 and 16 tasks they could only have detected a difference of about 30 points.
The black-at-merge pack has 36 fully specified tasks with a current issue, so the same comparison can now detect a much smaller difference.
This experiment repeats Haiku against Sonnet on that set and adds Opus 5.5.

## Hypotheses

1. Sonnet 5.5 resolves more of the headline tasks than Haiku 5.5 (the e001 hypothesis, repeated on a larger set).
2. Opus 5.5 resolves more of the headline tasks than Sonnet 5.5.

## Design

- Tasks: the 36 tasks of the black-at-merge headline set on 2026-12-04: fully specified after review and not flagged stale (`experiment.json` lists them).
  Each task starts from its pull request's merge commit with the fix reversed, in the environment pinned to its merge date.
  The unit labels the tasks were chosen by are frozen in `labels.json` with this file.
- Arms: `claude-haiku-5-5`, `claude-sonnet-5-5` (the reference arm) and `claude-opus-5-5`.
- Effort: `medium` for all three, passed as `--effort medium`.
  This is the level the pinned CLI uses when no level is given, so the Haiku and Sonnet arms run as they did in e001 and e002, and the model is the only difference between arms.
  Every trial row records the level requested and the levels the session transcript reports.
- Everything else as in e001 and e002: Claude Code 2.1.336, headless, the same prompt, 60 turns at most, a 30-minute limit, WebFetch and WebSearch disabled, and network `api_only` (the agent container reaches only the model API, through an allowlist proxy).
- Trials: 3 per task and arm, 324 in all.
- Before this file was committed, one smoke trial ran Opus 5.5 at `--effort medium` on #5687, a task outside this set, to check the pipeline end to end; it is not part of the experiment.
- Order: every (task, arm, trial) cell runs in one random order fixed by the seed, so all arms see the same conditions over time.
- Every trial starts from a fresh copy of the task workspace and a fresh Claude Code session.

## Primary metric and analysis

- Primary metric: resolve rate, the mean over tasks of each task's share of resolved trials.
  A trial is resolved when every FAIL_TO_PASS test passes and every other test that passes at the task's base commit still passes.
- Two comparisons against the reference arm: Haiku minus Sonnet, and Opus minus Sonnet.
  Each is the mean per-task difference with a percentile bootstrap interval that resamples tasks (10,000 resamples, seeded).
- There are two comparisons, so each uses alpha 0.025 (Bonferroni), and its interval is a 97.5% interval.
- Planned minimum detectable effect: about 21 points per comparison, for 36 tasks, an assumed standard deviation of 0.4 for the per-task difference, alpha 0.025 and power 0.8.
  e001 and e002 observed 0.36 and 0.21, so 0.4 is conservative.

## Decision rule

- A difference is called only if its 97.5% interval excludes zero.
- Hypothesis 1 is supported if the Haiku minus Sonnet interval lies below zero, and hypothesis 2 if the Opus minus Sonnet interval lies above zero.
- If an interval includes zero, the report says no difference can be called and states the MDE; it does not say the arms are equal.
- A called difference smaller than the planned MDE is reported as fragile.
- The verdict in `results.md` is produced by the code from the trials table; nothing is ranked by hand.

## Guardrails

As in e001 and e002:

- Infrastructure failures are retried up to 2 times; a cell that still fails is excluded and reported.
  If more than 10% of attempts are infrastructure failures, the results are reported as unreliable.
- Every trial must report `apiKeySource: none`, meaning the subscription and never an API key.
- Every transcript is audited for network commands, and flagged trials are reviewed by hand before results are reported.
- Trials that edit tests outside the task are regraded as in e002 (`regrade.jsonl`), and the regrade is reported.
- Every trial must report the requested effort level and no other in its transcript; a trial that does not is reported.

## Secondary measures

Reported per arm, without tests: median turns, model time, wall time, output tokens, the list-price estimate that Claude Code computes (not billed), and the share of the subscription windows used.
The observed spread of per-task differences is reported, to plan the next experiment's size.

## Stopping and budget

- The batch pauses when a trial reports the 5-hour window above 60%, until the window resets.
- The batch stops when a trial reports the 7-day window above 25%, and the results cover the trials settled so far.
  e001 and e002 used about 2% of the 7-day window for 162 trials with Haiku and Sonnet; Opus is expected to use more per trial.
- Any refusal by the rate limiter stops the batch.

## Changes after this point

- If a task statement label changes after the first trial, the primary analysis stays on the tasks frozen here, and the changed set is reported as a sensitivity analysis.
- Any other change to the design after the first trial is recorded in `results-notes.md` with its reason, and the affected trials are reported apart.
