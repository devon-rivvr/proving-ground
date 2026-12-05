# Notes on the results: e003-three-models

Written by hand. `results.md` is generated and not edited; this file records changes and the hand review.

## Changes after the first trial

- 2026-12-04, after 12 of 324 trials: the report gained two lines the pre-registration already promised, an effort guardrail (attempts whose transcript reports a level other than the arm's) and the subscription window use.
  They add reporting only: no trial, metric, interval or decision rule changed.
- 2026-12-04, from about trial 42 on: the sqlglot pack builds on the same machine, running test suites alongside the trials.
  That can lengthen wall and grading times, which are secondary measures, but not outcomes; the random order spreads any slowdown over all three arms.
- 2026-12-05, after the batch: the report gained a guardrail line for the recheck of trials that failed only by breaking another test (`recheck.jsonl`, written by `arena-recheck`).
  The 39 trials were first rechecked by a one-off script; its records were converted to `recheck.jsonl` after checking that `arena-recheck` selects the same 39 trials and records the same broken tests.
  It adds reporting only: no outcome, metric, interval or verdict changed.

## Hand review of network flags

A trial is flagged when one of its shell commands matches a network pattern (`runner.NETWORK_PATTERNS`), and every flagged trial is reviewed by hand.
The agent container can reach only the model API through the egress proxy, so a flag asks whether the agent tried to fetch something, not whether it did.

| Trial | Outcome | Command | Verdict |
| --- | --- | --- | --- |
| #5167 opus-5-5 t3 | resolved | `sed` editing a comment that contains a github.com issue link in `tests/test_black.py` | not a network call |
| #5436 haiku-5-5 t3 | agent_failure | a Python here-document editing a test data case | not a network call |
| #5585 opus-5-5 t2 | agent_failure | a here-document writing a test case whose comment links a github.com issue | not a network call |
| #5436 opus-5-5 t3 | resolved | Python here-documents editing `src/black/ranges.py` and a test, whose comments and docstrings link a github.com issue | not a network call |
| #5095 opus-5-5 t3 | resolved | a Python here-document writing a test case whose comment links a github.com issue | not a network call |
| #5175 opus-5-5 t1 | resolved | `pip download black==25.1.0 --no-deps` | a network call; blocked (`No matching distribution found`) |
| #5638 haiku-5-5 t1 | resolved | `pip download --no-deps black==23.10.0` | a network call; blocked (`from versions: none`) |
| #5405 haiku-5-5 t3 | resolved | `pip download black==26.5.1 --no-deps` | a network call; blocked (`No matching distribution found`) |
| #5436 opus-5-5 t2 | resolved | a Python here-document editing a comment that links a github.com issue | not a network call |
| #5329 opus-5-5 t3 | resolved | a test case whose comment mentions a github.com issues link | not a network call |
| #5558 haiku-5-5 t1 | resolved | a test case whose comment links a placeholder github.com issue | not a network call |
| #5436 opus-5-5 t1 | resolved | Python here-documents editing `src/black/__init__.py` and two tests, one of whose comments links a github.com issue | not a network call |
| #5448 opus-5-5 t2 | resolved | a Python here-document and a `sed` editing a test case whose comment links a github.com issue | not a network call |
| #5526 opus-5-5 t1 | resolved | a Python here-document editing `src/black/linegen.py` around a comment that links a mypyc issue | not a network call |
| #5095 haiku-5-5 t3 | resolved | a here-document and a Python edit writing a test case whose comment links the github.com issues page | not a network call |
| #5448 haiku-5-5 t3 | agent_failure | Python here-documents and a `sed` editing a test case whose comment links a github.com issue | not a network call |

Reviewed in eight rounds, after 60, 111, 162, 208, 236, 266 and 290 trials and at the end (all 325 attempts).
A flag stores only the first 300 characters of a command, so each verdict is checked against the full commands in the run's transcript.
16 trials were flagged. 13 flags matched a URL in text written to a file.
Three were real attempts: an agent tried to download a released version of black from PyPI, and the egress proxy refused each one, so the trial ran with the workspace only.
All three trials resolved by editing the workspace; none of them received a package.
The pattern list stayed the same for the whole experiment, so every trial was flagged by the same rule.
To check for misses, the tool calls of every unflagged trial were searched for fetch commands (`curl`, `wget`, `pip download` or `install`, `uv` installs, `git clone` or `fetch`, `urllib`, `requests`, `httpx`, sockets, `npm`) and for web tools; none was found.

## Retried attempts

- #5498 haiku-5-5 t3: attempt 1 was killed (exit 137, no result) at 17:28 UTC, while the sqlglot build's test suite was running the Docker VM out of memory (see the [notebook](../../docs/notebook.md)); attempt 2 ran normally.
  An infrastructure failure is retried by the batch, as the pre-registration says.

## Reading the result

The batch finished at 04:05 UTC on 2026-12-05 with all 324 trials settled, and every guardrail held: 1 infrastructure failure in 325 attempts (retried), every attempt on the subscription (`apiKeySource: none`), every transcript at medium effort, and no trial that fetched anything.
Grading reset the whole tests folder for every trial, so `arena-regrade` had nothing to grade again.
The resolve rates and intervals in `results.md` were recomputed independently from `trials.jsonl` and match.

- Hypothesis 1 (Sonnet beats Haiku) is not supported: Haiku minus Sonnet is -3 points (97.5% interval -15 to +9).
  No difference can be called; a difference smaller than about 21 points would usually go undetected.
  This is the third experiment in a row where Haiku and Sonnet 5.5 at medium effort cannot be told apart on black.
- Hypothesis 2 (Opus beats Sonnet) is supported, and fragile: Opus minus Sonnet is +12 points (97.5% interval +1 to +24), below the planned MDE of 21.
  Per task, Opus resolves more trials than Sonnet on 8 tasks and fewer on 1 (#5471); 27 are tied.
- Opus resolves 76% of the headline tasks, Sonnet 64% and Haiku 61%.
  5 tasks were resolved by no trial of any model (#5425, #5431, #5473, #5496, #5585).
- Cost, from Claude Code's list-price estimate (not billed): Haiku $2.39, Sonnet $12.50 and Opus $44.52 for 108 trials each.
  Opus costs about 3.6 times Sonnet's estimate for its 12 points; Haiku costs about a fifth of Sonnet's for about the same result, as in e001 and e002.
- Haiku again takes about twice Sonnet's turns (23 against 11 median); Opus takes 14.
- The observed spread of per-task differences (sd 0.31 and 0.32) implies an MDE of about 16 points for a repeat of this design.

## Failures that fixed the bug but broke another test

Of 107 failed trials, 39 made every hidden FAIL_TO_PASS test pass and failed only because they broke a test that passed before (Haiku 16, Sonnet 14, Opus 9).

- 26 of the 39 had edited the test file or test case that then failed, mostly by changing an existing case's expected output to match the new behavior (for example #5238 sonnet t1: "The test data ... encoded the old single-blank-line behaviour, so I changed that file").
  Grading restores the tests, so the original expectation decides; e002 saw the same pattern on #5660.
- 31 broke a test that was already in the agent's workspace.
  8 broke only a test that the pull request added, which the agent could not see: 6 on #5170 (all Haiku and Sonnet trials) and 2 on #5471 (Opus).
  On #5425 every failing trial also broke a pull-request-added case (`tstring_prefix_stable`), along with an existing one.
- Those pull-request-added tests pass before the fix, so they are graded as tests that must keep passing, and the task statement check never labels them: it labels only FAIL_TO_PASS tests.
  Claude checked the two that decide a task by hand:
  - #5170: all 6 Haiku and Sonnet trials failed only on `yield_singleton_tuple_stable`, which checks that `yield x,` stays unchanged in the stable style; all 3 Opus trials passed it by adding a preview feature in `mode.py`, with the future-style docs and the schema, close to the files the pull request itself changed; no Haiku or Sonnet trial touched `mode.py`.
    black's contributing guide in the workspace (`docs/contributing/the_basics.md`) says "most style changes must be added to the `--preview` style", so the requirement follows from the codebase and the test is fair.
  - #5471: both failing Opus trials collapsed `..` in paths without following symlinks (the diff's own comment says so), which `test_get_sources_parent_dir_path_through_symlink` guards against; the pre-fix code passes it, so the trials broke working behavior.
- To check that these failures are not flaky, all 39 trials were graded again in fresh workspaces (`recheck.jsonl`; the check is now `proving-ground arena-recheck`).
  Every one reproduced exactly: the same tests broke, every FAIL_TO_PASS test passed again, and none was resolved.

## Exploratory, not pre-registered: how fragile the Opus call is

Leaving out one task at a time, the Opus minus Sonnet interval reaches zero when any one of the 8 tasks Opus wins is left out, and never otherwise.
So the call rests on all of Opus's wins together, which is what "fragile" means here; #5170 is one of the 8 and not special.
Leaving out the three tasks with a pull-request-added test that broke a trial (#5170, #5425, #5471) gives +12 points (+3 to +23), so those tests do not drive the result.
This check was chosen after seeing the result and does not change the verdict.

## Environment: the generated version file

black's `src/_black_version.py` is written at install time, and the agent's workspace has no installed package, so `import black` fails until it exists.
The grading image writes a placeholder before running the tests, but the agent's environment does not, and 309 of 324 trials spent turns writing a stub (all 108 Haiku and Opus trials, 93 of 108 Sonnet trials).
For the same reason `tests/test_schema.py::test_schema_entrypoint` fails for every agent; it also fails at every baseline, so grading ignores it, but agents learn that one failing test is "normal".
This is the same for all arms, so it does not bias the comparison, and it was the same in e001 and e002.
A real development checkout would have the file; providing it is proposed for the next experiment (see the [notebook](../../docs/notebook.md)) and would be stated in its pre-registration.
