# Notes on the results: e003-three-models

Written by hand. `results.md` is generated and not edited; this file records changes and the hand review.

## Changes after the first trial

- 2026-12-04, after 12 of 324 trials: the report gained two lines the pre-registration already promised, an effort guardrail (attempts whose transcript reports a level other than the arm's) and the subscription window use.
  They add reporting only: no trial, metric, interval or decision rule changed.
- 2026-12-04, from about trial 42 on: the sqlglot pack builds on the same machine, running test suites alongside the trials.
  That can lengthen wall and grading times, which are secondary measures, but not outcomes; the random order spreads any slowdown over all three arms.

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

Reviewed in seven rounds, after 60, 111, 162, 208, 236, 266 and 290 trials.
A flag stores only the first 300 characters of a command, so each verdict is checked against the full commands in the run's transcript.
Twelve flags matched a URL in text written to a file.
Three were real attempts: an agent tried to download a released version of black from PyPI, and the egress proxy refused each one, so the trial ran with the workspace only.
All three trials resolved by editing the workspace; none of them received a package.
The pattern list stays as it is until e003 ends, so every trial is flagged by the same rule.
To check for misses, the tool calls of every unflagged trial were searched for fetch commands (`curl`, `wget`, `pip download` or `install`, `uv` installs, `git clone` or `fetch`, `urllib`, `requests`, `httpx`, sockets, `npm`) and for web tools; none was found.

## Retried attempts

- #5498 haiku-5-5 t3: attempt 1 was killed (exit 137, no result) at 17:28 UTC, while the sqlglot build's test suite was running the Docker VM out of memory (see the [notebook](../../docs/notebook.md)); attempt 2 ran normally.
  An infrastructure failure is retried by the batch, as the pre-registration says.
