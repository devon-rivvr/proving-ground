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

Phase 0: setup.

- [x] Repository created
- [x] Target repository chosen: [psf/black](https://github.com/psf/black)
- [x] Feasibility check: five of five merged pull requests became valid tasks ([write-up](spikes/black-feasibility/README.md))
- [x] Headless agent runs working in Docker on the subscription ([write-up](spikes/headless-run/README.md))
- [ ] Task statement check: every FAIL_TO_PASS test must follow from the issue
- [ ] Run limits measured over a batch, and the behavior at the limit

## Usage

Requires [uv](https://docs.astral.sh/uv/), Docker and the GitHub CLI.
Agent runs and the task statement check use a Claude subscription token from `claude setup-token`, stored in `~/.config/proving-ground/oauth-token` with mode 600.
They refuse to start if `ANTHROPIC_API_KEY` is set.

```sh
uv sync
git clone https://github.com/psf/black .work/black
docker build -t pg-black-test docker/black-test
docker build -t pg-agent docker/agent
docker build -t pg-egress-proxy docker/egress-proxy   # for network mode api_only

uv run proving-ground baseline        # run the suite on main, record the passing tests
uv run proving-ground build           # turn every candidate pull request into a task
uv run proving-ground spec            # label each FAIL_TO_PASS test: specified by the issue or not
uv run proving-ground review-sheet    # write taskpacks/black/spec-review.md for people to review
uv run proving-ground summary
uv run proving-ground run 5785 --model claude-sonnet-5-5
```

Agent containers run in one of two network modes.
`api_only` (the default for `run` and for experiments from e002 on) puts the container on an internal Docker network whose only way out is an allowlist proxy that admits `api.anthropic.com`, so the agent cannot fetch the upstream fix.
`open` gives the container normal internet access; every transcript is still audited for network commands.

Task definitions are committed under `taskpacks/<target>/`.
Clones, workspaces and run output live under `.work/` and can be rebuilt.

## Development

```sh
uv run pytest
uv run ruff check && uv run ruff format --check
```

## License

MIT
