# Notes on the results: e005-rewrite-sqlglot

Written by hand. `results.md` is generated and not edited; this file records changes and the hand review.

## Changes after the first trial

- No change to the design, the metric, the analysis, the decision rule or the frozen labels.
- The 7-day stop was raised from 40% to 50% by Devon on 2026-12-07 at about 13:30 UTC, in both experiments' `experiment.json`.
  At the rate the window was rising, it would have reached 40% about 70 trials into e005b-rewrite-black and paused the batch until the 2026-12-08 17:00 UTC reset.
  The stop guards Devon's own use of the subscription, not the measurement.
  This batch had loaded 40% when it started and ended at 38%, so the stop never acted on it.
- The batch ran as one process from 2026-12-06 19:19 UTC to 2026-12-08 03:27 UTC, without a stop or a resume.
- It paused twice, while the machine hibernated because its battery ran out: from 22:57 UTC on 2026-12-06 to 02:01 UTC on 2026-12-07, and from 00:52 to 02:44 UTC on 2026-12-08.
  The process resumed on wake each time. The trial timer measures time awake, so no trial came near its 30-minute limit because of a pause, and the trials in flight settled normally: #8993 rewritten t3 resolved in 158 seconds, and #8588 rewritten t2 resolved in 242 seconds.
  After the first pause, `caffeinate` kept the machine from sleeping on AC power, and later from idle sleep on battery, until the batch ended.
- Other work shared the machine, so trials took about 2.2 to 2.8 minutes against the 1.5 planned.
  That lengthens wall and model times, which are secondary measures, not outcomes; the random order spreads any slowdown over both arms.

## Infrastructure failures

None: 0 of 708 attempts.

## Hand review of network flags

No trial was flagged.
The tool calls of every attempt (6,017 in all) were also searched for fetch commands, by each command's raw text, with the search used for e004 (curl, wget, pip and uv installs and downloads, `python -m pip`, git's network commands, Python HTTP and socket calls, npm and apt installs, ssh and scp).
It found none.
The same search, run on e004's trials, finds e004's two known fetches (#9020 and #9066), so a zero here is not a blind spot.

## Statements

Every trial row's statement hash matches its arm's committed statement: the rewrite's `statement_sha` for the rewritten arm and the original issue's `original_statement_sha` for the issue arm, 0 mismatches in 708 rows.

## Recheck of trials that broke another test

16 trials passed every FAIL_TO_PASS test but broke another test (14 rewritten, 2 issue); graded again in a fresh workspace (`arena-recheck`, 2026-12-08), all 16 failed the same way, breaking the same tests.
They come from 6 tasks, and within each task every such trial broke the same existing test:

| Task | Trials (issue, rewritten) | Test broken |
| --- | --- | --- |
| #7921 | 0, 1 | `test_case_sensitive_json_dot_access` |
| #8948 | 0, 3 | `test_execute_return_status` |
| #9004 | 0, 3 | `test_bigquery` |
| #9119 | 0, 1 | `test_var_len_args_spill_into_var_len_arg_key` |
| #9144 | 2, 3 | `test_duckdb` |
| #9263 | 0, 3 | `test_sqlite_date_datetime_comparison` |

So these failures are a property of the task, not noise: the obvious fix breaks an existing case, as in e004.
Nearly all are in the rewritten arm because the issue arm rarely got as far as passing the hidden tests.

## Effort

Every one of the 708 attempts requested `--effort medium`, and every transcript reports `medium` and no other level.

## Reading the result

- With the issue as written, Sonnet 5.5 resolved 5% of the 118 tasks; with the rewritten issue, 87%: a difference of +82 points, 95% interval +75 to +88.
  The interval lies above zero, so the hypothesis is supported: on sqlglot tasks that are not fully specified, stating what the hidden tests check makes Sonnet resolve far more of them.
  The difference is about 8 times the planned MDE (10 points); the observed spread (sd 0.35) implies an MDE of 9 points for a repeat.
- No task did worse with the rewrite.
  87 tasks went from 0 of 3 to 3 of 3, 15 more improved, 5 were 3 of 3 in both arms, and 11 were 0 of 3 in both.
- The gain sits where the pre-registration said it should if the addition works as intended.
  Units labeled not specified went from 7% to 94%; units labeled specified went from 75% to 92%.
  The not-specified units account for most of the change. The specified units also rose, which fits a task resolving only when all its units pass: an agent that gets one unit wrong often leaves the whole change half done.
- After the rewrite, these tasks are about as solvable as the tasks that were clear to begin with: in e004, Sonnet 5.5 resolved 88% of sqlglot's 126 fully specified tasks, against 87% here.
  The tasks differ, so this is a reading in words, not a test. It says the low rate on unclear tasks comes mostly from missing information, not from harder code.
- The 47 failed rewritten trials: 33 missed a hidden test, and 14 passed every hidden test but broke another test.
  Of the 11 tasks that no rewritten trial resolved, 4 (#8948, #9004, #9144, #9263) passed every hidden test in all three trials and broke the same other test each time (all confirmed by the recheck), and 7 missed a hidden test.
  One of the 7, #9070, was read against its rewrite: the addition states correctly that the type is `TIMESTAMP` and gives the exact outputs, and the agent's change still annotated `DATETIME` and `INTERVAL`, so the failure is the agent's.
- This is an upper bound, as the pre-registration says: the writer saw the hidden tests, which a real ticket writer cannot.
  It measures what a fully specified ticket is worth, not what a better ticket-writing habit would gain.
- Cost: the rewritten arm's list-price estimate was $66.42 against the issue arm's $43.34, 53% more, but $0.22 per resolved trial against $2.41.
  It took a median of 9 turns and 94 seconds against 8 turns and 75 seconds.
- Subscription use: the 7-day window went from 25% to 38%, 13 points for this experiment alone, against the 8 to 15 points expected for both.
