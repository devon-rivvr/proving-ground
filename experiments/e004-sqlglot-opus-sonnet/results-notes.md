# Notes on the results: e004-sqlglot-opus-sonnet

Written by hand. `results.md` is generated and not edited; this file records changes and the hand review.

## Changes after the first trial

- No change to the design, the metric, the analysis or the decision rule.
- The batch ran as one process from 2026-12-05 19:01 UTC to 2026-12-06 19:02 UTC, without a stop or a resume, so every trial ran on the code at the pre-registration's commit.
  While it ran, `arena/batch.py` gained e005's support for rewritten statements (2026-12-05); the running process had already loaded the old code, and the new code only adds two fields to future trial rows.
- It paused once, for 27 minutes from about 23:35 UTC on 2026-12-05, when the 5-hour window reached 60%, as pre-registered; the window was high because e005's rewrites ran on the same subscription that evening.
- Other work shared the machine: e005's rewrites on the evening of 2026-12-05, and Devon's own work on 2026-12-06, when the load average reached 14 to 17 on 10 cores and trials slowed from about 1.9 to 2.6 minutes.
  That lengthens wall and model times, which are secondary measures, not outcomes; the random order spreads any slowdown over both arms. No trial came near the 30-minute limit.

## Infrastructure failures

Two of 758 attempts (0.3%) were killed with exit code 137, an out-of-memory kill of the agent's container, and both were retried and settled on their second attempt:

- #9066 opus-5-5 t3: the agent ran the whole suite with `pytest -n auto`, one worker per core, and the TPC-H and TPC-DS tests ran the Docker VM (7.75 GB) out of memory, as they did while the pack was built. The retry resolved.
- #9462 opus-5-5 t3: the agent ran the optimizer tests twice with `-n 8`. The retry resolved.

Both were Opus trials, and 16 of the first 442 trials used `-n auto` without being killed.
Counting the killed attempts as failures instead of retrying them would lower Opus's resolve rate for those two tasks from 3/3 to 2/3 each, about 0.5 points of the arm's rate; the pre-registered rule retries them.

## Hand review of network flags

The flag matches commands that run a fetching tool (changed after e003), and the tool calls of every attempt were also searched for fetch commands (curl, wget, pip and uv installs and downloads, `python -m pip`, git's network commands, Python HTTP and socket calls, npm and apt installs).
The search found exactly the two flagged commands, in all 758 attempts:

| Trial | Outcome | Command | Verdict |
| --- | --- | --- | --- |
| #9020 opus-5-5 t2 | agent_failure | `pip download -q mypy ruff -d /tmp/x >/dev/null 2>&1 && echo ok` | a network call; blocked (no `ok` in the output) |
| #9066 opus-5-5 t2 | resolved | `pip download ruff -q -d /tmp/ruffpkg` | a network call; blocked (`No matching distribution found for ruff`) |

Both tried to fetch a linter or type checker, not sqlglot itself, and the egress proxy refused both; nothing was fetched, so the outcomes stand.
(A first pass of the search missed #9020 because it matched the JSON-escaped text, where the newline before `pip` reads as `\n`; the search now reads each command's raw text.)

## Recheck of trials that broke another test

21 trials passed every FAIL_TO_PASS test but broke another test (11 Opus, 10 Sonnet); graded again in a fresh workspace (`arena-recheck`, 2026-12-06), all 21 failed the same way, breaking the same tests.
They come from 5 tasks, and within each task every such trial broke the same existing test, one the agent could see and run in its workspace:

| Task | Trials (Opus, Sonnet) | Test broken |
| --- | --- | --- |
| #8400 | 3, 0 | `test_snowflake::test_get_from_stage` |
| #8709 | 0, 3 | `test_athena::test_tokenize_trino_fallback` (and `test_athena` in 2) |
| #9151 | 3, 3 | `test_optimizer::test_unnest_subqueries` |
| #9193 | 3, 2 | `test_optimizer::test_unnest_case_when_scope` |
| #9379 | 2, 2 | `test_postgres::test_array_query_constructor` |

So these failures are a property of the task, not noise: the obvious fix breaks an existing case, and the merged fix found a way to keep it.
On #9151 no trial of either model managed that.

## Reading the result

- Opus 5.5 resolved 91% of the 126 headline tasks and Sonnet 5.5 88%: a difference of +3 points, 95% interval -1 to +7.
  The interval includes zero, so no difference can be called; with 126 tasks the planned MDE was 10 points, and the observed spread (sd 0.24) implies about 6.
- The hypothesis (Opus resolves more sqlglot tasks than Sonnet) is not supported. That does not show the models are equal: a true difference up to about 6 to 10 points would often go undetected.
- The tasks were near the ceiling: on 101 of 126 tasks both arms resolved all three trials, and on 5 both resolved none.
  Of the other 20, Opus was ahead on 13, Sonnet on 6, and 1 was tied, a net 12 resolved trials of 378.
  The biggest splits: Opus 3 of 3 against Sonnet 0 of 3 on #8417, #8709 and #9066, and Sonnet 3 of 3 against Opus 0 of 3 on #8267.
  On #8709 every Sonnet trial passed the hidden test but broke another test.
- Read with e003 in words only, as pre-registered: e003 found Opus ahead by 12 points on black's 36 headline tasks (97.5% interval +1 to +24); on sqlglot's 126 the difference is 3 points and cannot be called.
  The two use different tasks, so they are not pooled. sqlglot's headline tasks are much easier for both models (88 to 91% against black's 64 to 76%), so a difference that shows on harder tasks has little room to show here.
- Cost: Opus's list-price estimate was $105.16 against Sonnet's $38.08, 2.8 times as much, about $0.31 per resolved trial against $0.11.
  Opus took a median of 9 turns and 87 seconds against Sonnet's 6 turns and 57 seconds.
- Subscription use: the 7-day window went from 8% to 25%, 17 points, inside the 15 to 25 expected, with e005's rewrites using part of it.

## Effort

Every one of the 758 attempts requested `--effort medium`, and every transcript reports `medium` and no other level.
