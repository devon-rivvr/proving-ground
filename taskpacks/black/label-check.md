# Label check: units flagged for a person

This sheet collects the evidence for the task statement labels that need Devon's decision.
Each label was set by the model judge and then by a blind review, with Claude settling disagreements.
The evidence below includes experiment outcomes, which were not available when the labels were set.

A changed label applies to future experiments only.
e001 and e002 keep the labels they ran with in their `labels.json`, because changing a label after seeing outcomes would bias their results.

**Decided 2026-12-04:** Devon accepted every recommendation below, including the `stale_issue` flag.
The decisions are recorded in the task files (`spec.review` and `details.stale_issue`).

Outcomes are resolved trials of 6 (3 per model), after the regrade.
The repro check runs the issue's own code examples on the task's starting code and on main (see the [README](README.md#issue-reproduction-check)).

## Summary

| Task | Current label | Why flagged | Outcome | Repro check | Recommendation |
| --- | --- | --- | --- | --- | --- |
| #5395 | specified | borderline call in review | 1/6 (e001) | shows bug | not specified |
| #5634 | specified | every trial failed | 0/6 (e001) | shows bug | not specified (second unit) |
| #5427 | not specified | borderline call in review | 0/6 (e002) | no example | keep |
| #5271 | not specified | issue no longer reproduces | 5/6 (e002) | no difference | mark stale |
| #5521 | not specified | issue probably stale | 0/6 (e002) | no difference | keep, mark stale |
| #5660 | not specified | issue probably stale | 0/6 (e002) | no difference | keep, mark stale |
| #5513 | not specified | judge only, no review yet | not run | no difference | keep |

The decision for each row is either to keep the label or to change it.
A second decision covers #5271, #5521 and #5660: whether stale issues need a status of their own (below).

## #5395: trailing comment after optional parentheses

- Issue [#3741](https://github.com/psf/black/issues/3741) (2023): a trailing comment after `del (...)` moves inside the parentheses when they contain own-line comments.
- The test also checks `value = (...)`, `return (...)`, `assert (...)` and `for ... in (...)`, and that `assert foo(...), (message)  # trailing` loses its redundant parentheses.
- The review labeled it specified because one root cause covers the statements, and noted that a fix for `del` alone would fail.
- e001: 1 of 6 trials resolved.
- Recommendation: not specified.
  Removing the redundant parentheses around an assert message is a behavior the issue does not ask for.

## #5634: trailing blank lines after an unclosed `# fmt: off`

- Issue [#496](https://github.com/psf/black/issues/496) (2018): blank lines at the end of the file are trimmed even inside `# fmt: off`.
- Two units, both labeled specified by the judge and by the blind reviewer.
- e001: 0 of 6.
  The trials fix the issue's example (an unclosed `# fmt: off` at the top level).
  The second unit (`test_fmt_off_unclosed_trailing_blank_lines`) also requires the same behavior when the unclosed `# fmt: off` sits inside a `def` or an `if` block, with trailing comments at the dedented level.
  How far an unclosed `# fmt: off` inside a block reaches is not stated in the issue.
- Recommendation: keep the first unit specified; label the second unit not specified.

## #5427: long string return annotation with parameters

- Issue [#3926](https://github.com/psf/black/issues/3926) (2023): a long string return annotation is not split when the function has parameters.
- The test adds cases beyond the issue: lines with a `# type: ignore` or `# fmt: skip` pragma stay as they are, and a string without spaces keeps the parameter split instead of being wrapped in parentheses.
- e002: 0 of 6.
  The issue has no Python code block, so the repro check cannot run.
- Recommendation: keep not specified.

## #5271: hugging brackets with two `type: ignore` comments

- Issue [#4036](https://github.com/psf/black/issues/4036) (2023): preview mode crashes with "not equivalent to the source" on a call with two `# type: ignore` comments.
- On the task's starting code, the issue's example formats correctly under `--preview` and `--unstable`: later changes to black already fixed that case.
  The agent gets a bug report it cannot reproduce.
- e002: 5 of 6 resolved anyway.
  The tests check related inputs that still fail, and the agents found them.
- Recommendation: keep not specified, and mark it stale (see below).

## #5521: string processing instability at line length 8

- Issue [#3424](https://github.com/psf/black/issues/3424) (2022): `print(...)` with a parenthesized string is unstable at `--line-length=8` with string processing.
- The test checks list, tuple and set literals and expects them unchanged; a fix that stabilizes on a different output fails.
- The repro check finds no difference on the issue's example.
- e002: 0 of 6.
- Recommendation: keep not specified, and mark it probably stale.

## #5660: comparisons in parentheses with a comment

- Issue [#638](https://github.com/psf/black/issues/638) (2018): a comparison in parentheses after a comment is not formatted stably.
- The pull request changed only the preview style and no existing test case.
- All 6 trials changed the stable style and rewrote the expected output of the same 3 existing test cases (`comments_in_blocks`, `comments_in_double_parens`, `function_trailing_comma`); none passed the preview test.
  The issue does not say the change belongs in preview.
- The repro check finds no difference on the issue's example.
- Recommendation: keep not specified, and mark it probably stale.

## #5513: an unclear error when the temporary directory path is too long

- Issue [#2105](https://github.com/psf/black/issues/2105): `black --diff` fails with a confusing `OSError: AF_UNIX path too long` when the temporary directory path is long.
- It joined the pack on 2026-12-04, after a builder bug had kept it out (see the [README](README.md#how-the-pack-was-built)), so only the `spec-v2` judge has labeled it.
- The judge labels all 3 units not specified.
  Two pin error messages the issue does not give (`AF_UNIX path limit`, `Cannot start multiprocessing manager for --diff`), which the deterministic `new_strings` check also finds.
  The third checks a helper's exact path-length limits on Linux and macOS, which the issue does not state.
- No experiment has run it.
- Recommendation: keep not specified.

## Stale issues: a status of their own?

Three not specified tasks (#5271, #5521, #5660) have an issue whose example no longer shows the bug on the task's starting code.
That is a different defect from a test that checks more than the issue says: the statement is out of date, not incomplete.
Mixing the two under one label makes the label's effect harder to read.

Recommendation: give the task pack a separate flag, `stale_issue`, set from the repro check and confirmed by a person, and keep stale tasks out of both the headline set and the next label experiment.
The other choice is to keep them under not specified, as now.
Building tasks at the pull request's own merge commit (the parent-commit proposal in `spikes/parent-commit/`) would make most issues current again.
