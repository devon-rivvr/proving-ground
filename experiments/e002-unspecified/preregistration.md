# Pre-registration: e002-unspecified

Written and committed before the first trial of this experiment.
The design is in `experiment.json`, and the analysis is the code in `proving_ground.arena` at the same commit.
e001-calibration was still running when this was written, and its results had not been analyzed.

## Purpose

The task statement check sorts tasks into fully specified (the headline set) and not fully specified.
This experiment asks whether that label matters to an agent's score.
If it does, excluding unspecified tasks from headline numbers is justified, and the size of the effect says how much an unfiltered benchmark understates agents.

## Hypotheses

1. Test level (closest to the question): on the same models and runs, test units labeled specified pass more often than units labeled not specified.
2. Task level: each model resolves a smaller share of the 16 not fully specified tasks than of the 11 fully specified tasks in e001.

## Design

- Tasks: the 16 valid black tasks that are not fully specified after the 2026-12-04 review (`experiment.json` lists them).
- Arms, trials and settings: as in e001 (`claude-haiku-5-5` and `claude-sonnet-5-5`, 3 trials each, Claude Code 2.1.336, 60 turns, 30 minutes, the same prompt), with a new seed.
- Network: `api_only`.
  The agent container can reach only the model API, through an allowlist proxy.
  e001 ran with open network access and an audit of every transcript.
  If no e001 trial ran a network command, the network mode cannot have changed any e001 outcome, and the comparison stands.
  If some did, those trials are listed and the comparison is reported with and without them.

## Analysis

- Test level: `comparison-with-e001-calibration.md` reports, per model, the pass rate of specified and not specified units across both experiments.
  A unit passes in a trial when all of its FAIL_TO_PASS tests pass, and each unit's pass rate counts equally.
  The specified units come mostly from e001 tasks, so this is also a comparison across tasks, but at the level of single tests.
- Task level: the same file reports, per model, the difference in resolve rate (e002 minus e001) with a 95% bootstrap interval that resamples each experiment's tasks separately.
- e002's own `results.md` also reports the paired Haiku and Sonnet comparison on its 16 tasks.

## Decision rule

- Hypothesis 2 is supported for a model only if the 95% interval of its difference lies below zero.
- Both comparisons are across different tasks, so a difference mixes the label with anything else that separates the task sets, such as difficulty.
  The report says so, and calls the label the cause only together with the test-level result.
- With 11 and 16 tasks, a task-level difference smaller than roughly 35 points will usually go undetected; a non-significant result is not evidence of no effect.

## Guardrails, stopping and changes

As in e001: infrastructure failures retried up to 2 times and then excluded; more than 10% infrastructure failures makes the results unreliable; `apiKeySource` must be `none`; flagged network commands are reviewed by hand; the batch pauses above 60% of the 5-hour window and stops above 25% of the 7-day window.
Any change after the first trial is recorded in `results-notes.md` with its reason.
