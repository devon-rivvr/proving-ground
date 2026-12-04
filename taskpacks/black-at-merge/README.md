# Task pack: psf/black, built at each merge commit

The second black pack.
It has the same 82 candidates as the [first pack](../black/README.md): pull requests merged into [psf/black](https://github.com/psf/black) between 2026-06-01 and 2026-12-03 that change `src/` and `tests/` and close exactly one issue.
The first pack builds every task on one commit of today's main, and only 28 of the 82 survive that.
This pack builds each task on its own pull request's merge commit, as SWE-bench does, and 79 survive.
The first pack stays frozen, because e001 and e002 ran on it.

## How the pack was built

For each candidate, `proving-ground --target black-at-merge build`:

1. pins the test environment to the merge date (below) and builds its images;
2. runs the whole suite at the merge commit, which gives that commit's baseline (`baselines/<sha>.json`);
3. reverses the pull request on the merge commit and runs the same checks as the first pack: reversal, no-op, oracle, leak and test ownership.

A task's `base_head` is its merge commit, and the grader refuses a baseline taken at any other commit.

| Result | Count |
| --- | --- |
| Valid | 79 |
| None of its tests fail after reversal | 3 |

All 79 reverse cleanly, with no three-way merge.
They carry 187 FAIL_TO_PASS tests, and no test fails at any merge commit before the reversal.
The 3 invalid candidates are #5381, #5414 (its new test case formats the same before and after) and #5450 (a performance fix).
The [parent-commit spike](../../spikes/parent-commit/README.md) predicted 75 valid tasks; the 4 pull requests that broke other tests on today's main are valid at their own merge commit.

| Merged in | Valid tasks |
| --- | --- |
| 2026-06 to 2026-08 | 13 |
| 2026-09 | 10 |
| 2026-10 | 39 |
| 2026-11 and 2026-12 | 17 |

### Environments pinned to the merge date

black does not pin its test dependencies, and its CI installs the latest.
So a merge commit's tests ran with whatever PyPI offered that day.
Its suite from before October 2026 crashes under pytest 9.2, for one.

For each task, `proving-ground.env` locks the dependencies the commit's `pyproject.toml` declares (the runtime dependencies, the `d` extra and the `tests` dependency group) with `uv pip compile --exclude-newer <merge time>`.
The lock is stored in `envs/<id>.txt`, where the id is a hash of the locked versions only, so tasks whose locks resolve to the same versions share an environment.
The 79 tasks use 24 environments (25 locks, counting the invalid candidates).
Each has a test image (`pg-black-test:<id>`) and an agent image (`pg-agent:<id>`), built by `proving-ground --target black-at-merge images`.
The resolved pytest is 9.0.3 for merges in June and 9.2.0 from late October, which matches the crash above.

## Task statement check

Every unit (a FAIL_TO_PASS test, or a test and its data file) was labeled by the `spec-v2` judge (`claude-haiku-5-5`), which sees the pull request's change to each test.
164 units in 79 tasks; the judge alone calls 33 tasks fully specified.

### Reviews carried from the first pack

18 tasks have the same issue, the same FAIL_TO_PASS tests and identical test files at both base commits.
Their reviewed labels, including Devon's decisions of 2026-12-04, were copied by `carry-reviews`, and each copied note says so.

### Fresh-batch review (2026-12-04)

The other 139 units, in 61 tasks, had never been reviewed.
Two blind reviewers (Claude agents) labeled them without seeing the judge's labels or the original fix; they could read and run the pre-fix code.
They agreed with the judge on 111 of 139 units (80%, Cohen's kappa 0.56), about the same as on the first pack (36 of 47, 77%).
Per task, the judge's verdict on full specification matched the review on 47 of 61 tasks.

Two more agents settled the 28 disagreements by checking each claim against the pre-fix code, running pre-fix black where the output decided the call.
2 went with the judge and 26 with the reviewer.
Claude then reran the hidden test on the pre-fix tree for 5 of the formatter units whose settlement rested on pre-fix output.
4 matched the settler's account.
On #5638 the settler's evidence was wrong (it said the test already passes; it fails because black drops the parentheses and writes a 93-character line), but the label held on the corrected evidence, which the task file records.
Every decision is recorded in the task file (`spec.review`), with the deciding fact.

The judge's errors, in both directions:

- It objected to cases that already pass before the fix and are not part of the change (#5095, #5498, #5533, #5585, #5687).
- It misread the code: on #5425 it missed a prefix reordering black already does; on #5433 it took a library function for a test helper.
- It called specified a test that pins an exception text, a message or an exit code the issue does not give (#5237, #5211, #5542), or a scenario the issue never shows (#5401, #5634).

After review, 36 tasks are fully specified.
The judge would have let 6 unfair tasks into that set (#5211, #5395, #5401, #5521, #5542, #5634) and kept 9 fair ones out (#5095, #5425, #5431, #5496, #5498, #5533, #5585, #5638, #5728).
So the judge is a useful first pass but not a gate: on both packs it gets about one unit in five wrong, in both directions.

## Issue reproduction check

`proving-ground --target black-at-merge repro` runs the issue's code blocks on the pre-fix tree and on the merge commit, as for the first pack.

- 47 tasks show the bug.
- 12 have no Python code block.
- 20 show no difference.

A probe finding no difference is not proof that the issue is stale, so each was checked by hand on the pre-fix code, running pre-fix black with the issue's flags:

- 5 issues are stale: their example already behaves as the issue asks before the fix, so an agent could not see the reported bug.
  #5271, #5521 and #5660 were already stale at their own merge commit (flags carried from the first pack's review).
  #5544's examples already format as asked; the bug shows only in a list or a dict, which the issue never mentions.
  #5646's desired layout is what the preview style already gives; the fix changes only preview.
  They are flagged in `details.stale_issue` and kept out of the headline set.
- 15 show a bug a code block cannot show: a configuration, path, CLI or cache bug (#5211, #5386, #5408, #5411, #5471, #5476, #5513, #5785), a performance bug (#5475), an example written as a diff (#5259, #5627), a form feed written as text (#5461), a t-string that the image's Python 3.12 cannot check (#5425), or a sketch whose bug shows in a close variant (#5516, #5562).

## Headline set

36 tasks are fully specified and have a current issue:
#5095, #5167, #5170, #5175, #5238, #5244, #5311, #5312, #5329, #5405, #5425, #5431, #5436, #5439, #5442, #5448, #5461, #5464, #5471, #5473, #5476, #5492, #5496, #5498, #5499, #5526, #5530, #5533, #5558, #5568, #5585, #5638, #5703, #5728, #5735 and #5777.
They include all 9 tasks of the first pack's headline set.
The other 43 tasks stay in the pack and are reported apart: each has a test the issue does not specify, and 5 of them also have a stale issue.

`spec-review.md` lists every unit with its label and review.

## Known limits

- The suite runs without the Jupyter extras, so notebook tasks cannot be built yet.
- All tasks come from one repository, and 39 of them from October 2026.
- All pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
  A model with a later cutoff needs tasks from after its cutoff.
- An environment is what PyPI offered at the merge time, which may differ from what black's CI happened to install that day.
