# Spike: headless agent runs on a Claude subscription

> This spike is kept as a record. Its code now lives in the `proving_ground` package; see the main README for how to run it.

Question: can the unmodified Claude Code CLI run headless in Docker on a Claude subscription seat, with no API key, and be graded automatically?

Answer: yes.
Two runs on one black task completed and were graded with no manual steps.

## Setup

- The agent image is `python:3.12-slim` with Claude Code 2.1.336 (pinned), git, ripgrep and black's test dependencies.
  It runs as a non-root user.
- Authentication is a subscription token from `claude setup-token`, kept in `~/.config/proving-ground/oauth-token` (mode 600).
  The runner passes it to Docker through a temporary env file that only the owner can read, never on the command line, and deletes the file after the run.
- The runner refuses to start if `ANTHROPIC_API_KEY` is set, because a present key always wins over the subscription in `-p` mode.
  Every run's init event reports `apiKeySource: none`.
- The agent gets the exported workspace from the feasibility spike: one commit, no history.
- The task statement is the issue the pull request closed, not the pull request description, which explains the fix.
- `WebFetch` and `WebSearch` are disabled.
  The container still has network access, which the agent needs to reach the model.
  Nothing yet stops it from fetching black's repository with `curl` or `git`, so transcripts must be audited until egress is restricted.
- Grading copies the agent's result, restores the pull request's test files from black's main, and runs the suite in the same image the feasibility spike used.

## Results

Task: [#5785](https://github.com/psf/black/pull/5785), from issue [#5784](https://github.com/psf/black/issues/5784) (a malformed `pyproject.toml` crashes black with a traceback).
Model: `claude-sonnet-5-5`.

| Trial | Turns | Model time | Wall time | List-price estimate | FAIL_TO_PASS | PASS_TO_PASS broken | Resolved |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 8 | 21 s | 28 s | $0.07 | 1 of 2 | 0 | no |
| 2 | 8 | 20 s | 26 s | $0.05 | 1 of 2 | 0 | no |

The list-price estimate is what Claude Code computes on the client.
It is not billed, because the run uses the subscription.

Haiku 5.5 (`claude-haiku-5-5`) and Sonnet 5.5 (`claude-sonnet-5-5`) are both available on the seat.

## What the spike found

### The task statement does not specify everything the tests check

Both trials made the same fix: catch the TOML error during project-root discovery and raise black's clean configuration error.
That is what the issue asks for, and the matching test passes.

The second test checks something the issue never mentions.
With an explicit, valid `--config` file and a broken `pyproject.toml` in the same folder, black must ignore the broken file and exit 0.
The original fix does this by treating the broken file as the project root without raising.
The agent's fix raises the clean error instead, so black exits 1.

This is the underspecification problem that made SWE-bench Verified remove tasks.
A task is fair only if a careful engineer could infer every FAIL_TO_PASS test from the task statement.
Taskpack needs a check for this, with a rule fixed before any comparison runs.

### Subscription limits can be measured without hitting them

The stream emits a `rate_limit_event` with the current usage of the 5-hour and 7-day windows.
The runner now stores it with every run.
After two runs both windows read 0, so a run of this size uses less than one unit of whatever the field counts.
Runs per window can be estimated from this field over a larger batch.

The same event reports `overageStatus: rejected` with reason `out_of_credits`.
When the seat reaches its limit, runs are refused, not billed as overage.

### Two trials gave the same patch

Both trials produced the same 9-line change to `src/black/files.py`.
One task and two trials say nothing about variance in general, but they show that repeated trials are cheap: about 25 seconds and well under 1% of a window each.

## Not checked yet

- What a run does when the window is used up: the error it returns and how the runner should classify it (an infrastructure failure, under the ground rules).
- Restricting the container's network to the model API only.
- Cassette replay through a proxy, which depends on the proxy forwarding the subscription's OAuth headers.

## Run it

Run the feasibility spike first, then:

```sh
docker build -t pg-agent spikes/headless-run
uv run python spikes/headless-run/run_task.py 5785 --model claude-sonnet-5-5
```

Each run is written to `.work/runs/pr-<number>-<timestamp>/`: the prompt, the stream, the Claude Code session transcript, the agent's diff, the grading output and `record.json`.
