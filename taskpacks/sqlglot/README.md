# Task pack: tobymao/sqlglot, built at each merge commit

The second repository, after [black](../black-at-merge/README.md).
[sqlglot](https://github.com/tobymao/sqlglot) is a SQL parser, transpiler and optimizer in pure Python, with dialects for about thirty databases.
Its users report dialect bugs as issues, usually with the input SQL and the expected output, and only maintainers open pull requests, so each task's statement is a user's issue.
It was chosen by the [second-target scouting](../../spikes/second-target/README.md) and approved by Devon on 2026-12-04, in addition to black.

## Candidates

`proving-ground --target sqlglot candidates` found 308 pull requests merged between 2026-06-01 and 2026-12-04 that change `sqlglot/` and `tests/` and close exactly one issue (`candidates.json`).
The pack was built in two batches: a random sample of 120 (seed 20261204) on 2026-12-04, and the other 188 on 2026-12-05, so that e004 could run on a larger headline set.
Both batches went through the same build, judge, repro check and blind review; the sections below give the totals, with the first batch's figures where they differ.

## How the pack was built

As for black-at-merge, each task starts at its pull request's merge commit, with the pull request reversed.
The build runs the suite at the merge commit (the baseline), then the reversal, no-op, oracle, leak and test ownership checks.

| Result | Count |
| --- | --- |
| Valid | 300 |
| None of its tests fail after reversal | 6 (#7807, #8476, #8537, #8573, #8908, #9026) |
| main's commit changes test files the pull request does not list | 2 (#7957, #8285) |

All 300 reverse cleanly and carry 540 FAIL_TO_PASS tests.
In the six with no failing test, the pull request's new assertions already pass before the fix: #7807 adds one, `parse_one("((SELECT 42), 1)", into=exp.Tuple)`; #8476 fixes the compiled extension, which the suite leaves out; #8573's new cases already give the expected result in pure Python; #8908 is a speed fix whose output does not change.

| Merged in | Valid tasks |
| --- | --- |
| 2026-06 | 13 |
| 2026-07 | 17 |
| 2026-08 | 25 |
| 2026-09 | 23 |
| 2026-10 | 63 |
| 2026-11 | 142 |
| 2026-12 | 17 |

### What was different from black

- **Test environment.** sqlglot keeps its test dependencies in `setup.py`, so the target locks a fixed list (duckdb, pandas, python-dateutil, pytz, pytest, pytest-xdist) to each merge date with `uv pip compile --exclude-newer`; the 300 tasks use 32 environments.
  pytest runs sqlglot's unittest suite from source, without the optional C extension (`tests/test_sqlglotc.py` is left out).
- **Four workers.** With one worker per core, the executor's TPC-H and TPC-DS tests ran the Docker VM out of memory and crashed workers looked like failing tests; the suite runs four workers, and images carry a hash of their recipe so an outdated one is rebuilt.
- **Fixture files.** Many tests read their cases from `tests/fixtures/optimizer/<name>.sql`, and many fixes add cases there only.
  A test is linked to the pull request, and shown to the judge and the reviewers, with every fixture file its function names that the pull request changed (72 of the 540 units).
- **History rewrites.** The merge commits of #7880, #7957, #8285, #8360, #8523 and #8709 are not on today's main.
  In each case the merged commit was amended and force-pushed 4 to 17 minutes later, on the same parent, and main holds the amended commit; it changes the same files with different content (for #8709 it also rewrites the tokenizer's fallback).
  The build uses main's commit and records GitHub's in `details.github_merge_commit`, so the workspace, the hidden tests, the judge's diff and the grading all come from the fix as it stands on main.
  The main commits of #7957 and #8285 also change test files that the pull request on GitHub does not list, so those two are invalid.
  (Until 2026-12-05 this README said the copies of #8523 and #8709 were the same change; GitHub's commits show they are not.)
- **Tests broken at a merge commit.** #8856 broke four tests (`test_is_precedence` in three modules, and `test_simplify`) that pass at its parent, and #8877 fixed them two days later; #8874 was merged in between.
  Grading counts only tests that pass at the task's merge commit, so for #8856 and #8874 the four are left out and no agent is penalized either way.
  No other task's merge commit has a failing test.

## Task statement check

Every unit (a FAIL_TO_PASS test, with any fixture file it reads that the pull request changed) was labeled by the `spec-v4` judge (`claude-haiku-5-5`), which sees the issue, the test and the pull request's change to it, the test's failure on the pre-fix code, and can read the pre-fix code.
On its own it called 128 of the 300 tasks fully specified (47 of the first 116).

### Blind review (2026-12-04 and 2026-12-05)

The review follows the black-at-merge process, with the prompts in [review/README.md](review/README.md), once per batch:

1. Two blind reviewers (Claude agents) each labeled half of the batch's units (199 in the first, 341 in the second), without the judge's labels or the fix.
   They could read the pre-fix code; in the first batch, where a call turned on what a reasonable fix does, both reviewers also applied the issue's own suggested fix and ran it.
2. Two more agents settled the disagreements by checking each claim against the pre-fix code, running pre-fix sqlglot, or a copy with the issue's suggested fix, where it decided the call.
   In the first batch 2 of 20 went with the judge and 18 with the reviewer; in the second, 8 of 43 with the judge and 35 with the reviewer.
3. Claude checked the settlers' factual claims on 12 tasks against the pre-fix code and the pull request's diff, running the code where a claim was about what it does; every claim held.
   First batch: #8230, #8464, #8538, #8832, #9288, #9494.
   Second batch: #7880 (the extra fixture cases already pass, and the existing USING path gives the chained join's exact output), #8417 (dropping the stripping of `DATE()` passes the hidden T-SQL test), #8433 (none of the new COALESCE cases fails before the fix), #9119 (T-SQL writes `CHAR` through `rename_func`, so a fix in `chr_sql` leaves it unchanged), #9330 (before the fix `x.eq(1).eq(True)` gives `x = 1 = TRUE`, which SQL already reads as the test's `(x = 1) = TRUE`), and #9397 (`INNER ARRAY JOIN` round-trips as `ARRAY INNER JOIN` before the fix, a bug the issue never mentions).

The judge agreed with the review on 487 of 540 units (90%, Cohen's kappa 0.80): 181 of 199 in the first batch (kappa 0.82) and 306 of 341 in the second (kappa 0.79), against 80% and 0.56 on black-at-merge's fresh batch, where it was `spec-v2` without the failure or the code.
Per task, its full-specification verdict matched on 278 of 300.

It would have let 12 unfair tasks into the headline set and kept 10 fair ones out.
In the first batch:

- Let in: #9491 and #9504, where the issue proposes a fix that fails the hidden test (in #9504 the proposed patch gives `u.b` where the test wants `t.a`); and #7929, where the test pins one of two reasonable outputs (rewriting `INSERT ... SET` to `VALUES`).
- Kept out: #8538, where it objected to assertions outside the pull request's diff; #8733 and #9382, where its claims about what a natural fix produces were wrong when run; #7737 and #8230, where the expected message or keyword follows from code the pre-fix tree already has.

In the second batch:

- Let in: #7921, #7961, #7977, #8816, #8992, #9015, #9297, #9397 and #9445.
  Typical reasons: the test also needs a second bug fixed that the issue never mentions (#9397's `INNER ARRAY JOIN`, #9015's swallowed `+ 1 * 2`), or the fix the issue points to fails a new case when run (#8992).
- Kept out: #7880, #8417, #8813, #9168 and #9193, where the cases it objected to already pass before the fix or follow from the natural fix when run.

Every decision is in the task file (`spec.review`), with the deciding fact; `spec-review.md` lists every unit with its label and review, and `review/` and `review/round-2/` hold each batch's inputs.

## Issue reproduction check

`proving-ground --target sqlglot repro` runs the issue's code blocks on the pre-fix tree and on the merge commit: a Python block as an interactive session (printing each expression's value and each exception), a SQL block parsed, written and optimized in each dialect the issue names.

- 272 tasks show the bug (105 of the first 116).
- 18 have no code block and 10 show no difference.

Claude checked these 28 by hand ([review/repro_hand_check.py](review/repro_hand_check.py)), recording each verdict in `details.issue_repro_review` or `details.stale_issue`:

- 25 show the bug once the example runs as intended: a snippet that is not valid Python as written (a missing parenthesis, interactive prompts, a SQL line pasted into Python), code outside a fenced block or in an unclosed one, a later statement the first one's error hid, output the snippet computes but never prints, a bug that shows with `pretty=True`, and a performance bug seen by counting tokenizer passes (#8709).
  Among them: #8037's first part is already fixed at the pre-fix code and only its second part shows the bug; #8564 asks a design question, and the pre-fix code behaves as it describes; #9328 (a typo in the example) and #9325 show the bug in a close variant (for #9325, with `spark, version=3.5`, a setting the issue says does not exist).
- #7702 is stale: at its pre-fix code neither the issue's SQL nor the construction it describes crashes, and only a Snowflake `BOOLXOR`, which the issue never mentions, still does.
- In #8642 and #9374 the merged change does not fix the issue's own bug.
  #9374's pull request says it fixes reserved words left unquoted for Databricks, but its merged commit only adds `CURRENT_PATH` handling, and the issue's example gives the same unquoted output before and after.
  #8642's fix adds cache evictions where GROUP BY and ORDER BY positions are expanded, not in the function the issue names.
  Their hidden tests check behavior the issue does not ask for, so the review and the judge label them not specified, which keeps them out of the headline set.

## Headline set

126 tasks are fully specified and have a current issue: the 49 of the first batch and 77 of the second.
`proving-ground --target sqlglot summary` gives the counts, and an experiment's `experiment.json` lists the tasks it runs on.
The other 174 tasks stay in the pack and are reported apart: each has a unit its issue does not specify, and #7702 also has a stale issue.

## Known limits

- A sqlglot test method stops at its first failing assertion, so the judge's pre-fix failure shows only the first; the judge and the reviewers still see every assertion the pull request adds.
- All tasks come from one repository; 142 of the 300 valid tasks were merged in November 2026.
- All pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
- sqlglot ships its own `CLAUDE.md` and `AGENTS.md` at each merge commit; the agent's workspace includes them, as it includes any repository file.
