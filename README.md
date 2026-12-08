# proving-ground

Validated coding tasks mined from a real repository's history, and honest statistics for comparing coding-agent setups.

## Why

In 2026, most claims about coding agents are practices without measurements.
Context files that did not help, memory that decayed and flagship benchmarks with broken tasks were all found by someone measuring.
This project builds the instrument first: tasks you can trust, and comparisons that say when a difference is too small to see.

## What it will contain

- `taskpack` turns merged pull requests into tasks by reversing the change on today's code, then keeps only tasks that pass four checks: the original fix passes, doing nothing fails, a cheating agent fails, and a seeded wrong patch is rejected.
- `arena` runs agent setups on the same tasks with repeated, paired trials, and reports differences with confidence intervals and the smallest effect the budget can detect.
- `recorder` keeps a record of every model call and tool call, linked to the commit it produced.

Later phases add a measured factory (an orchestration layer that publishes its defect escape rate), a run debugger that forks and bisects failed runs, and a factory that improves its own policies, scored only on pull requests merged after a cutoff date.

## Ground rules

- Every experiment names its primary metric and guardrails before it runs.
- Every comparison states its minimum detectable effect up front and refuses to rank differences below it.
- Every trial ends as an agent failure, a gate failure or an infrastructure failure, and infrastructure failures are handled by a rule fixed in advance.
- Results that do not hold up are published too.

## Status

The [lab notebook](docs/notebook.md) records every decision, finding and idea as it happens.

Phase 1: the first task pack and the first experiments.

- [x] Repository created
- [x] Target repository chosen: [psf/black](https://github.com/psf/black)
- [x] Feasibility check: five of five merged pull requests became valid tasks ([write-up](spikes/black-feasibility/README.md))
- [x] Headless agent runs working in Docker on the subscription ([write-up](spikes/headless-run/README.md))
- [x] First task pack: 28 valid tasks from 82 candidate pull requests ([taskpacks/black](taskpacks/black/README.md))
- [x] Task statement check: every FAIL_TO_PASS test labeled by a model judge, then reviewed; 11 tasks are fully specified
- [x] [e001-calibration](experiments/e001-calibration/): Haiku 5.5 against Sonnet 5.5 on the 11 fully specified tasks, 3 trials each
- [x] [e002-unspecified](experiments/e002-unspecified/): the same arms on the 16 tasks that are not fully specified.
  Both models resolve about 40 points fewer of them than of e001's tasks, and the test-level comparison points the same way ([notes](experiments/e002-unspecified/results-notes.md))
- [x] A person's check of the flagged task statement labels ([label check](taskpacks/black/label-check.md)): the headline set is now 9 tasks, and 3 stale issues are flagged
- [x] A second black pack built at each pull request's merge commit, with test environments pinned to the merge date ([taskpacks/black-at-merge](taskpacks/black-at-merge/README.md)): 79 valid tasks, 36 in the headline set
- [x] The judge checked on a fresh batch: blind reviewers agreed with it on 111 of 139 units (80%), and every disagreement was settled against the code
- [x] A better judge ([spike](spikes/judge-v3/README.md)): showing it each test's failure before the fix, and letting it read the code, raised agreement with the reviewed labels on held-out tasks from 73% to 81% of units
- [x] A second repository, [tobymao/sqlglot](https://github.com/tobymao/sqlglot) ([taskpacks/sqlglot](taskpacks/sqlglot/README.md)): 300 valid tasks from 308 candidates, 126 in the headline set.
  Its labels went through the same blind review, and the judge agreed with it on 487 of 540 units (90%)
- [x] [e003-three-models](experiments/e003-three-models/): Haiku, Sonnet and Opus 5.5, all at medium effort, on the 36 headline tasks of the second pack, 324 trials.
  Opus resolves 12 points more than Sonnet (76% against 64%, 97.5% interval +1 to +24), a called but fragile difference; Haiku (61%) and Sonnet still cannot be told apart ([notes](experiments/e003-three-models/results-notes.md))
- [x] [e004-sqlglot-opus-sonnet](experiments/e004-sqlglot-opus-sonnet/): Opus against Sonnet 5.5 at medium effort on sqlglot's 126 headline tasks, 756 trials.
  No difference can be called: Opus 91%, Sonnet 88%, +3 points (95% interval -1 to +7); both models resolved every trial on 101 of the 126 tasks, so the tasks were near the ceiling ([notes](experiments/e004-sqlglot-opus-sonnet/results-notes.md))
- [x] [e005-rewrite-sqlglot](experiments/e005-rewrite-sqlglot/) and [e005b-rewrite-black](experiments/e005b-rewrite-black/): does adding to an unclear issue the behavior its tests check make Sonnet 5.5 resolve more tasks? 918 trials.
  Yes: from 5% to 87% on 118 sqlglot tasks (+82 points, 95% interval +75 to +88) and from 21% to 75% on 35 black tasks (+54, +39 to +69), an upper bound because the rewrites were written from the hidden tests ([sqlglot notes](experiments/e005-rewrite-sqlglot/results-notes.md), [black notes](experiments/e005b-rewrite-black/results-notes.md))

## Usage

Requires [uv](https://docs.astral.sh/uv/), Docker and the GitHub CLI.
Agent runs and the task statement check use a Claude subscription token from `claude setup-token`, stored in `~/.config/proving-ground/oauth-token` with mode 600.
They refuse to start if `ANTHROPIC_API_KEY` is set.

```sh
uv sync
git clone https://github.com/psf/black .work/black
docker build -t pg-egress-proxy docker/egress-proxy   # for network mode api_only
uv run proving-ground images          # build the test and agent images

uv run proving-ground baseline        # run the suite on main, record the passing tests
uv run proving-ground build           # turn every candidate pull request into a task
uv run proving-ground --target black-at-merge build 5735   # build at the merge commit instead (below)
uv run proving-ground spec            # label each FAIL_TO_PASS test: specified by the issue or not
uv run proving-ground review-sheet    # write taskpacks/black/spec-review.md for people to review
uv run proving-ground summary
uv run proving-ground run 5785 --model claude-sonnet-5-5

uv run proving-ground arena-run e001-calibration       # run or resume an experiment, then write results.md
uv run proving-ground arena-report e001-calibration    # write results.md again from trials.jsonl
uv run proving-ground arena-regrade e001-calibration   # grade again trials that edited tests outside their task
uv run proving-ground arena-compare e001-calibration e002-unspecified
```

An experiment is a folder under `experiments/`.
Its design (`experiment.json`) and pre-registration are committed before the first trial, trials are appended to `trials.jsonl`, and `results.md` is generated from that table and never edited.

Agent containers run in one of two network modes.
`api_only` (the default for `run` and for experiments from e002 on) puts the container on an internal Docker network whose only way out is an allowlist proxy that admits `api.anthropic.com`, so the agent cannot fetch the upstream fix.
`open` gives the container normal internet access; every transcript is still audited for network commands.

There are two packs from the same pull requests of black.
`black` reverses every pull request on one main commit, in one environment with the latest test dependencies.
`black-at-merge` reverses each pull request on its own merge commit, as SWE-bench does, with a baseline per task and the test dependencies PyPI offered on its merge date (`proving_ground.env`).
Each pinned environment has its own test and agent image; `build`, `run` and `arena-run` build any that are missing.

Task definitions are committed under `taskpacks/<target>/`.
Clones, workspaces and run output live under `.work/` and can be rebuilt.

## Development

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```

## License

MIT
