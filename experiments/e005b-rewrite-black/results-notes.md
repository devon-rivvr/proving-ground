# Notes on the results: e005b-rewrite-black

Written by hand. `results.md` is generated and not edited; this file records changes and the hand review.
This is the replication of [e005-rewrite-sqlglot](../e005-rewrite-sqlglot/results-notes.md) on a second repository, with the same design; it does not decide the hypothesis.

## Changes after the first trial

- No change to the design, the metric, the analysis, the decision rule or the frozen labels.
- The 7-day stop was raised from 40% to 50% by Devon on 2026-12-07, before this batch started, in both experiments' `experiment.json`; the stop guards Devon's own use of the subscription, not the measurement.
  This batch loaded 50%; the window passed 40% about 100 trials in and ended at 42%, so under the old stop it would have paused until the 2026-12-08 17:00 UTC reset.
- The batch started when e005-rewrite-sqlglot ended and ran from 2026-12-08 03:27 UTC to 07:48 UTC without a pause; the longest trial took 275 seconds.

## Infrastructure failures

None: 0 of 210 attempts.

## Hand review of network flags

One trial was flagged, and the tool calls of every attempt (2,648 in all) were also searched for fetch commands with the search used for e004 and e005-rewrite-sqlglot; it found only the flagged command:

| Trial | Outcome | Command | Verdict |
| --- | --- | --- | --- |
| #5395 issue t3 | agent_failure | `pip download nothing >/dev/null 2>&1`, inside a longer command that formats a test file and runs the tests | a network call; blocked (only the model API is reachable), output discarded, nothing fetched |

It asked for a package named `nothing`, so it looks like a stray line rather than an attempt to get anything; the outcome stands.

## Statements

Every trial row's statement hash matches its arm's committed statement, 0 mismatches in 210 rows.

## Recheck of trials that broke another test

9 trials passed every FAIL_TO_PASS test but broke another test (7 rewritten, 2 issue); graded again in a fresh workspace (`arena-recheck`, 2026-12-08), all 9 failed the same way, breaking the same tests:

| Task | Trials (issue, rewritten) | Test broken |
| --- | --- | --- |
| #5237 | 0, 3 | `test_report_normal`, `test_report_quiet`, `test_report_verbose` |
| #5487 | 0, 3 | `test_encoding_declaration_moved_without_effect` |
| #5518 | 2, 0 | `test_simple_format[method_chain_comment]` |
| #5634 | 0, 1 | `test_fmt_off_closed_trailing_blank_lines_are_normalized` |

As on sqlglot, within each task every such trial broke the same existing test.

## Effort

Every one of the 210 attempts requested `--effort medium`, and every transcript reports `medium` and no other level.

## Reading the result

- With the issue as written, Sonnet 5.5 resolved 21% of the 35 tasks; with the rewritten issue, 75%: a difference of +54 points, 95% interval +39 to +69.
  The interval lies above zero, so the replication agrees with sqlglot: stating what the hidden tests check makes Sonnet resolve far more of black's unclear tasks too.
  The difference is smaller than sqlglot's +82 because black's issues as written were already more useful (21% against 5%), and fewer rewritten black tasks were fully solved (75% against 87%).
  The observed spread (sd 0.45) implies an MDE of 21 points for a repeat.
- 14 tasks went from 0 of 3 to 3 of 3, 13 more improved, 4 were 3 of 3 in both arms, 3 were 0 of 3 in both, and 1 did worse.
- The gain sits in the units the issue left open: units labeled not specified went from 19% to 87%, units labeled specified from 70% to 100%.
  With the issue as written, the gap between specified and not specified units (70% against 19%) is the same shape e002 found on black (about 75 to 83% against 30%), and the rewrite closes most of it.
- After the rewrite, black's unclear tasks resolve at about the rate of its clear ones: in e003, Sonnet 5.5 resolved 64% of black's 36 fully specified tasks, against 75% here (different tasks, so a reading in words only).
- #5686 is the one task where the rewrite did worse: the issue arm resolved 3 of 3 and the rewritten arm 1 of 3.
  The addition was read against the hidden test and is correct: the listed cases stay unchanged and every other input keeps current main's output, which the test checks, including two oddly formatted cases (a nested pair of parentheses and the PyTorch snippet).
  But it frames the fix as "keep the parentheses", and the two failing trials changed when Black removes parentheses, which changed those two cases; every issue-arm trial, and the rewritten trial that passed, changed how the two comments join instead and left the rest alone.
  So the addition stated the behavior correctly and still steered the agent toward a broader change.
- The 26 failed rewritten trials: 19 missed a hidden test and 7 passed every hidden test but broke another test.
  Of the 3 tasks that no rewritten trial resolved, #5237 and #5487 passed every hidden test in all three trials and broke the same other tests each time (confirmed by the recheck), and #5304 missed its hidden test.
- The same limit as sqlglot: the writer saw the hidden tests, so this is an upper bound on what a fully specified ticket is worth.
- Cost: the rewritten arm's list-price estimate was $16.95 against the issue arm's $13.22, 28% more, and $0.21 per resolved trial against $0.60.
  Both took a median of 12 turns; median wall time was 57 seconds against 51.
- Subscription use: the 7-day window went from 38% to 42%; with e005-rewrite-sqlglot's 13 points, the two experiments used about 17 points, above the 8 to 15 expected.
