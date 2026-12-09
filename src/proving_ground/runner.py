"""One agent trial on one task, then grading.

Grading follows SWE-bench: the whole test directory is reset to main over the agent's
result, so neither the pull request's tests nor any other test can be changed by the agent,
then the whole suite runs. The task is resolved when every FAIL_TO_PASS test passes and
every other test that passes on main still passes.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.claude import run_claude
from proving_ground.config import Target
from proving_ground.env import agent_image, test_image
from proving_ground.shell import sh, write_output
from proving_ground.suite import run_suite, spec_path
from proving_ground.taskpack.model import Baseline, Task

# The CLI's --effort levels. With no flag, Claude Code 2.1.336 runs `claude -p` at "medium" for
# Haiku, Sonnet and Opus 5.5 (read from session transcripts on 2026-12-04), as e001 and e002 did.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

AGENT_PROMPT = """You are working in a checkout of the {repo} repository at /work.
Python 3.12 and the test dependencies are installed, and the source is on PYTHONPATH,
so the package and `pytest` work without installing anything.

Resolve this GitHub issue by changing the code in /work:

<issue>
{statement}
</issue>

Do not modify {changelog}. When you are done, the fix should be in the files in /work."""

# For a node target. The Python prompt above stays as it is, so earlier experiments' agents
# and later ones on the same packs read the same words.
NODE_AGENT_PROMPT = """You are working in a checkout of the {repo} repository at /work.
Node.js and the project's dependencies are installed, and node_modules is linked into
/work, so the project's scripts and tests work without installing anything.

Resolve this {statement_kind} by changing the code in /work:

<{tag}>
{statement}
</{tag}>

When you are done, the fix should be in the files in /work."""


def agent_prompt(target: Target, statement: str) -> str:
    if target.stack == "node":
        tag = "ticket" if target.statements == "file" else "issue"
        return NODE_AGENT_PROMPT.format(
            repo=target.repo, statement_kind=target.statement_kind, tag=tag, statement=statement
        )
    return AGENT_PROMPT.format(repo=target.repo, statement=statement, changelog=target.changelog)


def bash_commands(stdout: str) -> list[str]:
    commands = []
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("name") == "Bash":
                commands.append(str((block.get("input") or {}).get("command", "")))
    return commands


# Commands that fetch from the network. A URL on its own is not one: agents often write a
# link to an issue into a comment or a test case. Nor is a bare `npx`, which in a node
# project runs a tool the project has installed (`npx tsc`); only its forms that install a
# package are. Every flagged trial is reviewed by hand, and under network mode api_only
# none of these can reach anything but the model API.
NETWORK_PATTERN = re.compile(
    r"\b(?:curl|wget|pipx|bunx)\b|\bnpx\s+(?:-y|--yes|-p|--package)\b|\b(?:pnpm|yarn)\s+dlx\b"
    r"|\baiohttp\.ClientSession\b|\bhttpx\.(?:get|post|put|head|request|Client|AsyncClient)\b"
    r"|\bgit\s+(?:clone|fetch|pull|push|ls-remote|remote\s+add|submodule\s+update)\b"
    r"|\bpip3?\s+(?:install|download|wheel)\b"
    r"|\buv\s+(?:pip\s+install|add|sync|lock|tool\s+(?:install|run)|run\s+--with)\b|\buvx\b"
    r"|\bnpm\s+(?:install|i|ci|add|exec)\b"
    r"|\burllib\.request\b|\burlopen\(|\brequests\.(?:get|post|put|head|request|Session)\b"
    r"|\bhttp\.client\b|\bsocket\.(?:socket|create_connection)\b"
)
FLAG_CONTEXT = 150  # characters kept on each side of the first match


def network_flags(commands: list[str]) -> list[str]:
    """Each command that runs a fetching tool, cut to the text around its first match.

    The excerpt keeps the match itself, which a cut at the start of a long command can lose.
    """
    flags = []
    for command in commands:
        match = NETWORK_PATTERN.search(command)
        if match is None:
            continue
        start, end = max(0, match.start() - FLAG_CONTEXT), min(len(command), match.end() + FLAG_CONTEXT)
        flags.append(("..." if start else "") + command[start:end] + ("..." if end < len(command) else ""))
    return flags


def classify(agent: dict[str, Any], grade: dict[str, Any] | None) -> tuple[str, str]:
    """(outcome, reason). Outcome is resolved, agent_failure or infra_failure.

    Infrastructure failures are anything that says nothing about the agent: the CLI
    never produced a result, the API or the subscription refused the call, or the
    grading suite could not run. Running out of turns and a suite that hangs on the
    agent's code are the agent's failures.
    """
    rate = (agent.get("rate_limit") or {}).get("status")
    if rate and rate != "allowed":
        return "infra_failure", f"rate_limit_{rate}"
    if agent.get("result_subtype") is None:
        return "infra_failure", f"no_result_exit_{agent.get('exit_code')}"
    if agent.get("is_error") and agent.get("result_subtype") != "error_max_turns":
        return "infra_failure", f"cli_error_{agent.get('result_subtype')}_{agent.get('api_error_status')}"
    if grade is None or (not grade["suite_ran"] and not grade["suite_timed_out"]):
        return "infra_failure", "grading_suite_did_not_run"
    if grade["resolved"]:
        return "resolved", "all_tests_pass"
    if agent.get("result_subtype") == "error_max_turns":
        return "agent_failure", "max_turns"
    if grade["suite_timed_out"]:
        return "agent_failure", "suite_timed_out"
    return "agent_failure", "tests_fail"


def summarize_stream(stdout: str) -> dict[str, Any]:
    events = [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]
    init = next((e for e in events if e.get("type") == "system" and e.get("subtype") == "init"), {})
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    limits = [e["rate_limit_info"] for e in events if e.get("type") == "rate_limit_event"]
    tools: dict[str, int] = {}
    for event in events:
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools[block["name"]] = tools.get(block["name"], 0) + 1
    return {
        "model_reported": init.get("model"),
        "claude_code_version": init.get("claude_code_version"),
        "api_key_source": init.get("apiKeySource"),
        "result_subtype": result.get("subtype"),
        "is_error": result.get("is_error"),
        "api_error_status": result.get("api_error_status"),
        "num_turns": result.get("num_turns"),
        "duration_api_ms": result.get("duration_api_ms"),
        # Computed by Claude Code at list prices. Not billed: runs use the subscription.
        "list_price_estimate_usd": result.get("total_cost_usd"),
        "usage": result.get("usage"),
        "tool_calls": tools,
        # Subscription window usage after the run, for measuring runs per window.
        "rate_limit": limits[-1] if limits else None,
    }


def transcript_efforts(home: Path) -> list[str]:
    """The effort levels the session transcript records on the agent's turns.

    The stream does not report the effort level; the transcript Claude Code writes under
    its home folder does, on every assistant message.
    """
    levels: set[str] = set()
    for path in home.glob("projects/*/*.jsonl"):
        for line in path.read_text().splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "assistant" and event.get("effort"):
                levels.add(event["effort"])
    return sorted(levels)


DIFF_FILE = re.compile(r"^diff --git a/(\S+) b/(\S+)$", re.M)


def diff_files(diff: str) -> list[str]:
    """Every path a diff touches, old and new names both."""
    return sorted({p for pair in DIFF_FILE.findall(diff) for p in pair})


def workspace_diff(workspace: Path) -> tuple[str, list[str]]:
    """The agent's whole change, new files included, as a diff that `git apply` can replay."""
    sh("git", "add", "--all", "--intent-to-add", cwd=workspace)
    diff = sh("git", "diff", "--binary", cwd=workspace).stdout
    stat = sh("git", "diff", "--stat", cwd=workspace).stdout.strip().splitlines()
    return diff, stat


def reset_tests(clone: Path, head: str, tests_prefix: str, tree: Path) -> None:
    """Replace tree/<tests_prefix> with that directory as it is at head in clone.

    Files the agent added or changed under the prefix are discarded, and files it deleted
    come back, so an agent cannot pass by editing a test.
    """
    folder = tests_prefix.rstrip("/")
    shutil.rmtree(tree / folder, ignore_errors=True)
    archive = subprocess.run(["git", "archive", head, folder], cwd=clone, capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)


def spec_files(target: Target, task: Task) -> list[str]:
    """The spec files that hold a node task's FAIL_TO_PASS tests, as paths in the repository."""
    return sorted({spec_path(test, target.tests_prefix) for test in task.fail_to_pass})


def grade(target: Target, task: Task, baseline: Baseline, workspace: Path, run_dir: Path) -> dict[str, Any]:
    """Grade the agent's workspace with the tests reset.

    A node target grades in two stages, because its whole suite takes minutes: first only
    the spec files that hold the FAIL_TO_PASS tests; if one of those tests fails, the trial
    is not resolved whatever the rest of the suite does, so the grade stops there. Otherwise
    the whole suite runs and decides, as for every other target. The outcome is the one a
    single run of the whole suite gives; only the record of other tests broken is skipped."""
    if baseline.head != task.base_head:
        raise ValueError(f"#{task.number} starts at {task.base_head[:12]}, not at the baseline {baseline.head[:12]}")
    graded = run_dir / "graded"
    # node_modules is the image's dependencies, linked in for the agent (docker/node).
    shutil.copytree(workspace, graded, ignore=shutil.ignore_patterns(".git", "node_modules"))
    reset_tests(target.clone, baseline.head, target.tests_prefix, graded)
    image, timeout = test_image(target, task.env), target.suite_timeout_seconds
    if target.stack == "node":
        first = run_suite(
            image, graded, run_dir / "grade-fail-to-pass", timeout=timeout,
            only=spec_files(target, task), tests_prefix=target.tests_prefix,
        )  # fmt: skip
        f2p_failed = [t for t in task.fail_to_pass if first.outcomes.get(t) != "pass"]
        if first.ran and f2p_failed:
            return {
                "suite_ran": True,
                "suite_timed_out": False,
                "suite_stage": "fail_to_pass_only",
                "suite_crash_retried": first.isolated,
                "fail_to_pass_passed": len(task.fail_to_pass) - len(f2p_failed),
                "fail_to_pass_total": len(task.fail_to_pass),
                "fail_to_pass_failed": f2p_failed,
                "pass_to_pass_failed": [],
                "resolved": False,
                "tests_reset": "all",
            }
    result = run_suite(image, graded, run_dir / "grade", timeout=timeout, tests_prefix=target.tests_prefix)
    f2p_failed = [t for t in task.fail_to_pass if result.outcomes.get(t) != "pass"]
    p2p = set(baseline.passing) - set(task.fail_to_pass)
    p2p_failed = sorted(t for t in p2p if result.outcomes.get(t) != "pass")
    return {
        "suite_ran": result.ran,
        "suite_timed_out": result.timed_out,
        "suite_stage": "full",
        "suite_crash_retried": result.isolated,
        "fail_to_pass_passed": len(task.fail_to_pass) - len(f2p_failed),
        "fail_to_pass_total": len(task.fail_to_pass),
        "fail_to_pass_failed": f2p_failed,
        "pass_to_pass_failed": p2p_failed[:50],
        "resolved": result.ran and not f2p_failed and not p2p_failed,
        "tests_reset": "all",
    }


def run_trial(
    target: Target,
    task: Task,
    baseline: Baseline,
    model: str,
    *,
    max_turns: int = 60,
    timeout: float = 1800,
    network: str = "open",
    effort: str | None = None,
) -> dict[str, Any]:
    if effort is not None and effort not in EFFORT_LEVELS:
        raise ValueError(f"unknown effort level {effort!r}")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = target.runs() / f"pr-{task.number}-{stamp}"
    run_dir.mkdir(parents=True)
    workspace = run_dir / "workspace"
    shutil.copytree(target.workspace(task.number), workspace, symlinks=True)
    home = run_dir / "claude-home"  # keeps the session transcript with the run
    home.mkdir()

    prompt = agent_prompt(target, task.statement)
    (run_dir / "prompt.txt").write_text(prompt)
    args = [
        "--model", model,
        "--output-format", "stream-json", "--verbose",
        "--max-turns", str(max_turns),
        "--dangerously-skip-permissions",
        "--disallowedTools", "WebFetch,WebSearch",
    ]  # fmt: skip
    if effort is not None:
        args += ["--effort", effort]
    start = time.monotonic()
    try:
        mounts = {workspace: "/work", home: "/home/agent/.claude"}
        proc = run_claude(args, prompt, mounts=mounts, timeout=timeout, network=network, image=agent_image(task.env))
    except subprocess.TimeoutExpired as e:  # the CLI hung: no result, an infrastructure failure
        stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        proc = subprocess.CompletedProcess(args, returncode=-1, stdout=stdout, stderr="timeout")
    (run_dir / "stream.jsonl").write_text(proc.stdout)
    (run_dir / "stderr.txt").write_text(proc.stderr)

    record: dict[str, Any] = {
        "target": target.name,
        "task": task.number,
        "model": model,
        "effort": effort,  # as requested; None means the flag was not passed
        "network": network,
        "started_at": stamp,
        "base_head": baseline.head,
        "env": task.env,
        "agent": {"exit_code": proc.returncode, "wall_seconds": round(time.monotonic() - start, 1)}
        | summarize_stream(proc.stdout)
        | {"effort_reported": transcript_efforts(home)},
    }
    diff, stat = workspace_diff(workspace)
    write_output(run_dir / "agent.diff", diff)
    record["agent_diff_stat"] = stat
    record["agent_files"] = diff_files(diff)
    record["network_flags"] = network_flags(bash_commands(proc.stdout))
    record["grade"] = grade(target, task, baseline, workspace, run_dir) if record["agent"]["result_subtype"] else None
    record["outcome"], record["outcome_reason"] = classify(record["agent"], record["grade"])
    record["run_dir"] = str(run_dir)
    # Keep the evidence (diff, transcript, test results), not the two copies of the repository.
    shutil.rmtree(workspace, ignore_errors=True)
    shutil.rmtree(run_dir / "graded", ignore_errors=True)
    (run_dir / "record.json").write_text(json.dumps(record, indent=2) + "\n")
    return record
