# Pre-registration: e005-rewrite-sqlglot (and e005b-rewrite-black)

Approved by Devon on 2026-12-05, and committed before any rewrite used in the experiment was written and before the first trial.
The design is in `experiment.json`, the rewrite procedure in `proving_ground.taskpack.rewrite` (`rewrite-v1`), and the analysis is the code in `proving_ground.arena` at the same commit.
This is step 4 of the Plan in `docs/notebook.md`.
e005b-rewrite-black follows this same file; its own `preregistration.md` only points here.

## Purpose

e002 found that agents pass the hidden tests an issue specifies far more often than the tests it leaves open (about 75 to 83% against 30% on black), but that was a correlation: the unclear tasks may also be harder.
This experiment tests the cause directly.
It gives the same model the same tasks twice, once with the issue as written and once with the issue plus a short addition that states the behavior the hidden tests check and the issue leaves open.
If clearer issues cause better results, the rewritten arm resolves more tasks, and the gain sits in the tests the issue used to leave open.
The answer bears on how tickets for agents should be written.

## Hypothesis

On sqlglot tasks that are not fully specified, Sonnet 5.5 resolves more tasks when the issue states the behavior the hidden tests check than when it does not.

## Tasks

- Pool: sqlglot's valid tasks that are not fully specified after blind review (174), less #7702 (stale issue) and #8642 and #9374 (the merged change does not fix the issue's bug, so no addition to the issue can describe what the tests check without describing a different change): 171.
- A random sample of 120: `random.Random(20261207).sample(pool, 120)` over the sorted task numbers (the pilot below drew with seed 20261206).
- Each sampled task is rewritten once (below); a task whose rewrite fails its checks is left out and listed, with no replacement.
- e005b-rewrite-black runs the same design on all 38 eligible black-at-merge tasks (43 not fully specified, less the 5 with a stale issue: #5271, #5521, #5544, #5646, #5660), as a replication on a second repository.

## The rewrite (`rewrite-v1`)

- A writer (`claude-opus-5-5`) reads the issue, each hidden test with the pull request's change to it, its failure on the pre-fix code, its reviewed label and the reviewers' reason, and can read the pre-fix code.
  It never sees the fix.
- It writes an addition that states only what the tests labeled not specified check and the issue leaves open: inputs with exact expected outputs, exact messages, the names and arguments of functions or options the tests call that do not exist yet, and the choice among reasonable outputs.
  It must not say where or how to change the code, or why the code fails, and must not mention tests.
- The addition is appended under the issue's own text, after the line "**More detail on the expected behavior**"; the issue's text does not change.
- Three checks run on every addition:
  1. The task statement judge (`spec-v4`, `claude-haiku-5-5`, as used to build the packs) labels every unit again with the rewritten issue; every unit must be specified.
  2. A mechanical check flags any file the fix changes, or function or class the fix defines or edits, that the addition names but neither the issue nor the hidden tests do.
  3. A hint check (`claude-sonnet-5-5`, which sees the fix) lists any sentence that says where or how to change the code.
- A failed check sends the addition back to the writer once, with the problems; if the second addition fails, or the writer reports that a gap cannot be closed without describing the fix, the task is left out.
- Claude reads 12 passed rewrites chosen at random, and every left-out task, against the hidden tests and the fix, and records each finding in `taskpacks/sqlglot/rewrites/README.md`.
  A rewrite found to hint at the fix, or to leave a test open, is left out before the first trial.
- Every rewrite is committed under `taskpacks/<pack>/rewrites/rewrite-v1/` before the first trial, and each trial row records a hash of the statement the agent saw.

### Pilot

Before this file was drafted, the procedure ran on 6 tasks drawn at random from the two pools (seed 20261206: sqlglot #8063, #8843, #9400, #9485; black-at-merge #5241, #5449), to check the pipeline.
- All 6 passed: 5 at the first attempt, and #8843 at the second, after the hint check flagged three phrases about how the output is built ("remove the redundant inner parentheses").
- Every input and expected output the additions quote appears verbatim in the hidden tests; Claude checked this mechanically on 5 of the 6.
- The additions read like a careful reporter's follow-up: a table of inputs and expected outputs (#8843, #9485), the exact error type and a word its message must contain (#9400), or a formatter input with its expected output (#5241, #5449).
- Cost on Claude Code's list-price estimate: the writer $0.03 to $0.33 a task (more for sqlglot, whose tasks have more open cases), the hint check about $0.02, and the judge a few cents.
The prompt did not change after the pilot.
#9485 (sampled) and #5241 and #5449 (all black tasks are used) are written again with the rest, so that every rewrite in the experiment comes from the same run.

## Design

- Arms: `issue` (the reference arm: the issue as written) and `rewritten` (the issue with its `rewrite-v1` addition), both `claude-sonnet-5-5` at `--effort medium`.
  Sonnet was chosen because e002 and e003 measured it on unclear black tasks, and it costs about a third of Opus per trial.
- Everything else as in e004: Claude Code 2.1.336, headless, the same prompt, 60 turns at most, a 30-minute limit, WebFetch and WebSearch disabled, and network `api_only`.
- Trials: 3 per task and arm (720 at most on sqlglot, 228 on black).
- Order: every (task, arm, trial) cell runs in one random order fixed by the seed.
- Every trial starts from a fresh copy of the task workspace and a fresh session.
- The unit labels are frozen in `labels.json` before the first trial.

## Primary metric and analysis

- Primary metric: resolve rate, the mean over tasks of each task's share of resolved trials; a trial is resolved when every FAIL_TO_PASS test passes and every other test that passes at the task's base commit still passes.
- One primary comparison: on sqlglot, `rewritten` minus `issue`, the mean per-task difference with a percentile bootstrap interval resampling tasks (10,000 resamples, seeded); alpha 0.05, a 95% interval.
- Planned MDE: 11 points for 108 tasks (if about a tenth of rewrites fail) at an assumed standard deviation of 0.4, power 0.8; 9 points at e003's observed 0.32.
- e005b-rewrite-black is a secondary replication with its own 95% interval (MDE 18 points for 38 tasks); it does not decide the hypothesis.

## Decision rule

- The hypothesis is supported if the sqlglot interval lies above zero.
- If it includes zero, the report says no difference can be called and states the MDE.
- A called difference smaller than the MDE is reported as fragile.
- The verdict in `results.md` is produced by the code from the trials table.

## Secondary measures, reported without a test

- Test level: the pass rate of FAIL_TO_PASS units by their frozen label (specified or not), per arm.
  If the addition works as intended, the gain sits in the units labeled not specified, and the units labeled specified change little; this separates "the missing details help" from "a longer issue helps".
- The black replication's difference and interval.
- Per arm: median turns, model time, wall time, output tokens, the list-price estimate, and the windows' use.
- The spread of per-task differences, to size the next experiment.

## What this does not show

- The writer saw the hidden tests, which a real ticket writer cannot.
  The rewritten arm is therefore an upper bound: what a fully specified ticket is worth, not what a better ticket-writing habit would gain.
- The additions are written by a model; how people write them is a separate question.

## Guardrails

As in e004:

- Infrastructure failures are retried up to 2 times; a cell that still fails is excluded and reported; more than 10% infrastructure failures makes the results unreliable.
- Every trial must report `apiKeySource: none` and the requested effort level only.
- Every transcript is audited for network commands; flagged trials and fetch commands in unflagged trials are reviewed by hand.
- Grading resets the whole tests folder for every trial.
- Trials that pass every FAIL_TO_PASS test but break another are graded again in a fresh workspace (`arena-recheck`).
- Every trial row's statement hash must match its arm's committed statement.

## Stopping and budget

- The batch pauses when the 5-hour window passes 60%, and stops when the 7-day window passes 40%, resuming after it resets, as in e004.
- e002's Sonnet trials on unclear black tasks averaged $0.12 on Claude Code's list-price estimate, and e003 moved the 7-day window about 0.1 points per dollar, so the 948 trials should use about 11 points (8 to 15).
  The rewrites (158 tasks; an Opus writer and two checks per task, up to two attempts) should cost about $30 to $50, 3 to 5 points.
- The batch starts after e004's results are reported. e004 should end near 28% of the 7-day window, which resets on 2026-12-08 at 17:00 UTC, so e005 will likely pause at 40% until then.
- At about 1.5 minutes per Sonnet trial, the batch takes about 24 hours, plus any pause.

## Changes after this point

- If a label changes after the first trial, the primary analysis stays on the frozen labels and the changed set is a sensitivity analysis.
- Any other change is recorded in `results-notes.md` with its reason, and affected trials are reported apart.
