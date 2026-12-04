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

The first three were reviewed after 60 trials and the next two after 111; every one matched a URL in text written to a file.
The pattern list stays as it is until e003 ends, so every trial is flagged by the same rule.

## Retried attempts

- #5498 haiku-5-5 t3: attempt 1 was killed (exit 137, no result) at 17:28 UTC, while the sqlglot build's test suite was running the Docker VM out of memory (see the [notebook](../../docs/notebook.md)); attempt 2 ran normally.
  An infrastructure failure is retried by the batch, as the pre-registration says.
