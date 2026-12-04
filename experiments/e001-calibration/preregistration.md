# Pre-registration: e001-calibration

Written and committed before the first trial.
The design is in `experiment.json`, and the analysis is the code in `proving_ground.arena` at the same commit.

## Purpose

This experiment calibrates the instrument, not the models.
Haiku 5.5 and Sonnet 5.5 are expected to differ a lot on real bug fixes.
If the arena cannot see that difference on the headline set, it cannot see subtler ones, such as the effect of a context file or a prompt.
The experiment also measures what the next experiment needs to be planned: the spread of per-task differences, the share of the subscription windows one trial uses, and the rate of infrastructure failures.

## Hypothesis

Sonnet 5.5 resolves more of the headline tasks than Haiku 5.5.

## Design

- Tasks: the 11 fully specified tasks of the black pack after the 2026-12-04 review (`experiment.json` lists them).
- Arms: `claude-haiku-5-5` (baseline) and `claude-sonnet-5-5`, both through Claude Code 2.1.336, headless, in the `pg-agent` image, with the same prompt, 60 turns at most, a 30-minute limit, and WebFetch and WebSearch disabled.
- Trials: 3 per task and arm, 66 in all.
- Order: every (task, arm, trial) cell runs in one random order fixed by the seed, so both arms see the same conditions over the night.
- Every trial starts from a fresh copy of the task workspace and a fresh Claude Code session.

## Primary metric and analysis

- Primary metric: resolve rate, the mean over tasks of each task's share of resolved trials.
  A trial is resolved when every FAIL_TO_PASS test passes and every other test that passes on main still passes.
- Comparison: the mean per-task difference, Sonnet minus Haiku, with a 95% percentile bootstrap interval that resamples tasks (10,000 resamples, seeded).
- Planned minimum detectable effect: about 34 points, for 11 tasks, an assumed standard deviation of 0.4 for the per-task difference, alpha 0.05 and power 0.8.

## Decision rule

- A difference is called only if its 95% interval excludes zero.
- If the interval includes zero, the report says no difference can be called and states the MDE; it does not say the arms are equal.
- A called difference smaller than the planned MDE is reported as fragile.
- The verdict in `results.md` is produced by the code from the trials table; nothing is ranked by hand.

## Guardrails

- Infrastructure failures (the CLI produced no result, the API or the subscription refused the call, or the grading suite could not run) are retried up to 2 times.
  A cell that still fails is excluded and reported.
  If more than 10% of attempts are infrastructure failures, the results are reported as unreliable.
- Every trial must report `apiKeySource: none`, meaning the subscription and never an API key.
- Every transcript is audited for network commands.
  Flagged trials are reviewed by hand before results are reported.
  A trial that fetched black's source or the fix from the network is scored as unresolved, and the change is noted in the results.
- Trials that break tests outside the task are counted; they are already unresolved by definition.

## Secondary measures

Reported per arm, without tests: median turns, model time, wall time, output tokens, and the list-price estimate that Claude Code computes (not billed).
The observed spread of per-task differences is reported, to plan the next experiment's size.

## Stopping and budget

- The batch pauses when a trial reports the 5-hour window above 60%, until the window resets.
- The batch stops when a trial reports the 7-day window above 25%, and the results cover the trials settled so far.
- Any refusal by the rate limiter stops the batch.

## Changes after this point

- If the task statement labels change after Devon's check, the primary analysis stays on the 11 tasks frozen here.
  The changed set is reported as a sensitivity analysis.
- Any other change to the design after the first trial is recorded in `results-notes.md` with its reason, and the affected trials are reported apart.
