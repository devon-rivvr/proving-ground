# Task pack: tobymao/sqlglot, built at each merge commit

The second repository, after [black](../black-at-merge/README.md).
[sqlglot](https://github.com/tobymao/sqlglot) is a SQL parser, transpiler and optimizer in pure Python, with dialects for about thirty databases.
Its users report dialect bugs as issues, usually with the input SQL and the expected output, and only maintainers open pull requests, so each task's statement is a user's issue.
It was chosen by the [second-target scouting](../../spikes/second-target/README.md) and approved by Devon on 2026-12-04, in addition to black.

## Candidates

`proving-ground --target sqlglot candidates` found 308 pull requests merged between 2026-06-01 and 2026-12-04 that change `sqlglot/` and `tests/` and close exactly one issue (`candidates.json`).
A random sample of 120 (seed 20261204) was built first, to keep review manageable; the other 188 can be added later.

## How the pack was built

As for black-at-merge, each task starts at its pull request's merge commit, with the pull request reversed.
The build runs the suite at the merge commit (the baseline), then the reversal, no-op, oracle, leak and test ownership checks.

| Result | Count |
| --- | --- |
| Valid | 116 |
| None of its tests fail after reversal | 3 (#7807, #8537, #9026) |
| main's copy of the merge commit is a different change | 1 (#7957) |

All 116 reverse cleanly and carry 199 FAIL_TO_PASS tests; no test fails at any merge commit before the reversal.
In #7807, #8537 and #9026 the pull request's new assertions already pass before the fix (#7807 adds one, `parse_one("((SELECT 42), 1)", into=exp.Tuple)`).

| Merged in | Valid tasks |
| --- | --- |
| 2026-06 to 2026-08 | 23 |
| 2026-09 | 11 |
| 2026-10 | 25 |
| 2026-11 | 47 |
| 2026-12 | 10 |

### What was different from black

- **Test environment.** sqlglot keeps its test dependencies in `setup.py`, so the target locks a fixed list (duckdb, pandas, python-dateutil, pytz, pytest, pytest-xdist) to each merge date with `uv pip compile --exclude-newer`; the 116 tasks use 26 environments.
  pytest runs sqlglot's unittest suite from source, without the optional C extension (`tests/test_sqlglotc.py` is left out).
- **Four workers.** With one worker per core, the executor's TPC-H and TPC-DS tests ran the Docker VM out of memory and crashed workers looked like failing tests; the suite runs four workers, and images carry a hash of their recipe so an outdated one is rebuilt.
- **Fixture files.** Many tests read their cases from `tests/fixtures/optimizer/<name>.sql`, and many fixes add cases there only.
  A test is linked to the pull request, and shown to the judge and the reviewers, with every fixture file its function names that the pull request changed (25 of the 199 units).
- **History rewrites.** The merge commits of #7880, #7957, #8285, #8360, #8523 and #8709 are not on today's main.
  In each case the merged commit was amended and force-pushed 4 to 17 minutes later, on the same parent, and main holds the amended commit; it changes the same files with different content (for #8709 it also rewrites the tokenizer's fallback).
  The build uses main's commit and records GitHub's in `details.github_merge_commit`, so the workspace, the hidden tests, the judge's diff and the grading all come from the fix as it stands on main.
  The main commits of #7957 and #8285 also change test files that the pull request on GitHub does not list, so those two are invalid.
  (Until 2026-12-05 this README said the copies of #8523 and #8709 were the same change; GitHub's commits show they are not.)

## Task statement check

Every unit (a FAIL_TO_PASS test, with any fixture file it reads that the pull request changed) was labeled by the `spec-v4` judge (`claude-haiku-5-5`), which sees the issue, the test and the pull request's change to it, the test's failure on the pre-fix code, and can read the pre-fix code.
On its own it called 47 of the 116 tasks fully specified.

### Blind review (2026-12-04)

The review follows the black-at-merge process, with the prompts in [review/README.md](review/README.md):

1. Two blind reviewers (Claude agents) each labeled half of the 199 units, without the judge's labels or the fix.
   They could read and run the pre-fix code, and where a call turned on what a reasonable fix does, both applied the issue's own suggested fix and ran it.
2. Two more agents settled the 20 disagreements by checking each claim against the pre-fix code, running pre-fix sqlglot where it decided the call.
   2 went with the judge and 18 with the reviewer.
3. Claude checked the settlers' factual claims on 6 tasks against the pre-fix code and the pull request's diff (#8230, #8464, #8538, #8832, #9288, #9494), including a run of the minimal fix for #8832; every claim held.

The judge agreed with the review on 181 of 199 units (91%, Cohen's kappa 0.82), against 80% and 0.56 on black-at-merge's fresh batch, where it was `spec-v2` without the failure or the code.
Per task, its full-specification verdict matched on 108 of 116.

It would have let 3 unfair tasks into the headline set and kept 5 fair ones out:

- Let in: #9491 and #9504, where the issue proposes a fix that fails the hidden test (in #9504 the proposed patch gives `u.b` where the test wants `t.a`); and #7929, where the test pins one of two reasonable outputs (rewriting `INSERT ... SET` to `VALUES`).
- Kept out: #8538, where it objected to assertions outside the pull request's diff; #8733 and #9382, where its claims about what a natural fix produces were wrong when run; #7737 and #8230, where the expected message or keyword follows from code the pre-fix tree already has.

Every decision is in the task file (`spec.review`), with the deciding fact; `spec-review.md` lists every unit with its label and review.

## Issue reproduction check

`proving-ground --target sqlglot repro` runs the issue's code blocks on the pre-fix tree and on the merge commit: a Python block as an interactive session (printing each expression's value and each exception), a SQL block parsed, written and optimized in each dialect the issue names.

- 105 tasks show the bug.
- 6 have no code block and 5 show no difference.

Claude checked these 11 by hand ([review/repro_hand_check.py](review/repro_hand_check.py)), recording each verdict in `details.issue_repro_review` or `details.stale_issue`:

- 9 show the bug once the example runs as intended: a snippet that is not valid Python as written (#7970, #7983, #8463), code outside a fenced block (#9319, #9320), a later statement the first one's error hid (#9315), output the snippet computes but never prints (#9174), a bug that shows with `pretty=True` (#7770), and a performance bug seen by counting tokenizer passes (#8709).
- #9328 shows the bug in a close variant: its example has a typo (`derived as src * 2`).
- #7702 is stale: at its pre-fix code neither the issue's SQL nor the construction it describes crashes, and only a Snowflake `BOOLXOR`, which the issue never mentions, still does.

## Headline set

49 tasks are fully specified and have a current issue:
#7717, #7737, #7778, #7783, #7792, #7953, #8082, #8173, #8230, #8260, #8299, #8300, #8309, #8346, #8369, #8403, #8512, #8538, #8596, #8629, #8632, #8686, #8709, #8733, #8748, #8793, #8811, #8859, #8863, #8879, #8938, #8950, #8969, #8971, #8973, #9035, #9042, #9116, #9147, #9161, #9209, #9252, #9285, #9318, #9319, #9320, #9379, #9382 and #9462.
The other 67 tasks stay in the pack and are reported apart: each has a unit its issue does not specify, and #7702 also has a stale issue.

## Known limits

- A sqlglot test method stops at its first failing assertion, so the judge's pre-fix failure shows only the first; the judge and the reviewers still see every assertion the pull request adds.
- All tasks come from one repository and a random 120 of its 308 candidates; 47 of the 116 valid tasks were merged in November 2026.
- All pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
- sqlglot ships its own `CLAUDE.md` and `AGENTS.md` at each merge commit; the agent's workspace includes them, as it includes any repository file.
