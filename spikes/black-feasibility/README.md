# Spike: can psf/black's merged pull requests become tasks?

> This spike is kept as a record. Its code now lives in the `proving_ground` package; see the main README for how to run it.

Question: can a merged black pull request be reversed on today's code into a task that an agent can work on, with tests that decide pass or fail?

Answer: yes.
All five pull requests tried became valid tasks, with no manual fixes.
Black is confirmed as the first target repository.

## Method

Each task starts from black's main branch at `ed4f31b8` (2026-12-03), not from the commit before the pull request.
This is the Change2Task approach: the agent works on today's code, so the task does not depend on an old environment.

1. Agent workspace: reverse the whole pull request (source, tests and docs) with `git apply -R`.
   `CHANGES.md` changes on almost every pull request and conflicts often, so it is not patched.
   Instead, the lines the pull request added to it are removed.
2. No-op check: put the pull request's test files back and run the suite.
   The pull request's own tests must fail (FAIL_TO_PASS), and no other test may break.
3. Oracle check: put the rest of the pull request back.
   The tree must equal main (apart from `CHANGES.md`), and every FAIL_TO_PASS test must pass, with no regressions.
4. Export: copy the agent tree into a new repository with a single commit.

The suite runs in Docker (`python:3.12-slim`) with black's source mounted and on `PYTHONPATH`, so nothing is installed per task.

## Results

The baseline on main is 747 passing tests, 2 skipped, and 1 excluded test (`test_schema_entrypoint` needs black installed as a package).
One full run of the suite takes about 6.5 seconds with `pytest -n auto`.

| PR | Change | Merged | FAIL_TO_PASS | Other tests broken | Oracle |
| --- | --- | --- | --- | --- | --- |
| [#5779](https://github.com/psf/black/pull/5779) | Split async function arguments before type parameter bounds | 2026-12 | 1 | 0 | passes |
| [#5768](https://github.com/psf/black/pull/5768) | Fix parsing of starred expressions in subscripts | 2026-12 | 2 | 0 | passes |
| [#5744](https://github.com/psf/black/pull/5744) | Enable nested bracket hugging in preview mode | 2026-12 | 5 | 0 | passes |
| [#5785](https://github.com/psf/black/pull/5785) | Fix crash when auto-discovering malformed pyproject.toml | 2026-12 | 2 | 0 | passes |
| [#5687](https://github.com/psf/black/pull/5687) | Preserve whitespace in doctest docstrings | 2026-11 | 9 | 0 | passes |

The full output, with every FAIL_TO_PASS test ID, is written to `.work/out/report.json`.

## What the spike found

- Reversing only `src/` is not enough.
  Black's format tests are case files that hold both the input and the expected output, so leaving them in the workspace gives the answer away.
  The docs and `CHANGES.md` describe the change too.
  The whole pull request has to be reversed, and the tests come back only at grading time.
- Reversing only `src/` also breaks `test_feature_lists_are_up_to_date`, which checks that the docs list every preview feature.
  Reversing the docs with the code removes this false FAIL_TO_PASS test.
- `CHANGES.md` conflicted on two of the five pull requests, because later entries had landed next to it.
  Every other file in all five pull requests reversed cleanly.
- File contents alone are not the whole leak surface.
  A git worktree shares the clone's history, so `git log` would show the fix, and `git diff HEAD` would show exactly what was reversed.
  The agent must only ever see the exported repository.
- Black's test fixtures contain their own `.gitignore` files.
  A plain `git add -A` in the exported repository silently skipped 14 tracked fixtures, so the export force-adds an exact file list.
- Linking a failing test to the pull request needs two rules: format tests are named after their case file (`test_simple_format[case_name]`), and other tests live in a module the pull request edited, including class-based IDs such as `tests.test_black.BlackTestCase::...`.

## Leak check

For each task, every line of 30 or more characters that the pull request added was searched for in the exported workspace.
A line counts as a leak only when it is in the workspace and was not anywhere in the repository before the pull request.
All five tasks have zero leaks.
Lines that matched but were already in the repository (moved docs text, common test setup code) are not leaks.

## Not checked yet

- The other two of taskpack's four checks: that a cheating agent fails (for example, one that edits the tests) and that a seeded wrong patch is rejected.
- Task difficulty and whether the pull request description makes a fair task statement.
- Provenance: many recent black pull requests come from new accounts, and some may be agent-written.
  That does not make a task invalid, but the gold patch should not be treated as a human baseline without checking.
- Contamination: all five pull requests were merged after June 2026, the knowledge cutoff of the current Claude models.
  Later model releases need a later cutoff date for tasks.

## Run it

Needs Docker, `gh` and uv.

```sh
git clone https://github.com/psf/black .work/black
docker build -t pg-black-test spikes/black-feasibility
uv run python spikes/black-feasibility/reverse.py 5779 5768 5744 5785 5687
```

The agent workspaces are written to `.work/workspaces/pr-<number>`.
