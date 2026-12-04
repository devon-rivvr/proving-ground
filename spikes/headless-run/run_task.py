"""Phase 0 spike: one headless Claude Code run on one black task, then grade it.

The agent runs the unmodified `claude -p` CLI in Docker on the Claude subscription
(CLAUDE_CODE_OAUTH_TOKEN, read from ~/.config/proving-ground/oauth-token). An API key
is never used: the run refuses to start if ANTHROPIC_API_KEY is set.

Grading follows SWE-bench: the PR's test files are restored from black's main over the
agent's result, then the suite runs. The task resolves when every FAIL_TO_PASS test
passes and every test that passed on main still passes.

Usage: uv run python spikes/headless-run/run_task.py 5785 --model claude-sonnet-5-5
Needs the feasibility spike to have run first (it writes the workspaces and report.json).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work"
BLACK = WORK / "black"
SPIKE_OUT = WORK / "out"
RUNS = WORK / "runs"
AGENT_IMAGE = "pg-agent"
TEST_IMAGE = "pg-black-test"
TOKEN_FILE = Path.home() / ".config" / "proving-ground" / "oauth-token"
ENV_EXCLUDED = {"tests.test_schema::test_schema_entrypoint"}

PROMPT = """You are working in a checkout of the black Python code formatter at /work.
Python 3.12 and black's test dependencies are installed, and black's source is on PYTHONPATH,
so `python -m black` and `pytest` work without installing anything.

Resolve this GitHub issue by changing the code in /work:

<issue>
{issue}
</issue>

Do not modify CHANGES.md. When you are done, the fix should be in the files in /work."""


def sh(
    *args: str, cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, check=check, text=True, capture_output=True)


def junit_outcomes(junit: Path) -> dict[str, str]:
    results: dict[str, str] = {}
    if not junit.exists():
        return results
    for case in ET.parse(junit).getroot().iter("testcase"):
        test_id = f"{case.get('classname')}::{case.get('name')}"
        if case.find("failure") is not None or case.find("error") is not None:
            results[test_id] = "fail"
        elif case.find("skipped") is not None:
            results[test_id] = "skip"
        else:
            results[test_id] = "pass"
    return results


def task_statement(number: int) -> str:
    """The linked issue, not the PR description: the PR description explains the fix."""
    pr = json.loads(
        sh(
            "gh",
            "pr",
            "view",
            str(number),
            "-R",
            "psf/black",
            "--json",
            "closingIssuesReferences",
        ).stdout
    )
    issues = [i["number"] for i in pr["closingIssuesReferences"]]
    if len(issues) != 1:
        sys.exit(
            f"PR #{number} closes {len(issues)} issues; this spike needs exactly one."
        )
    issue = json.loads(
        sh(
            "gh",
            "issue",
            "view",
            str(issues[0]),
            "-R",
            "psf/black",
            "--json",
            "title,body",
        ).stdout
    )
    return f"{issue['title']}\n\n{issue['body']}"


def run_agent(
    workspace: Path, run_dir: Path, prompt: str, model: str, max_turns: int
) -> dict:
    token = TOKEN_FILE.read_text().strip()
    home = run_dir / "claude-home"  # keeps the session transcript with the run
    home.mkdir()
    with tempfile.NamedTemporaryFile(
        "w", dir=run_dir, prefix=".env-", delete=False
    ) as env_file:
        os.chmod(env_file.name, 0o600)
        env_file.write(f"CLAUDE_CODE_OAUTH_TOKEN={token}\n")
    cmd = [
        "nice", "-n", "10", "docker", "run", "--rm", "-i",
        "--env-file", env_file.name,
        "-v", f"{workspace}:/work",
        "-v", f"{home}:/home/agent/.claude",
        AGENT_IMAGE,
        "claude", "-p",
        "--model", model,
        "--output-format", "stream-json", "--verbose",
        "--max-turns", str(max_turns),
        "--dangerously-skip-permissions",
        "--disallowedTools", "WebFetch,WebSearch",
    ]  # fmt: skip
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd, check=False, input=prompt, text=True, capture_output=True, timeout=1800
        )
    finally:
        os.unlink(env_file.name)
    seconds = time.monotonic() - start
    (run_dir / "stream.jsonl").write_text(proc.stdout)
    (run_dir / "stderr.txt").write_text(proc.stderr)

    events = [
        json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")
    ]
    init = next(
        (e for e in events if e.get("type") == "system" and e.get("subtype") == "init"),
        {},
    )
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    limits = [
        e["rate_limit_info"] for e in events if e.get("type") == "rate_limit_event"
    ]
    tools: dict[str, int] = {}
    for event in events:
        for block in (event.get("message") or {}).get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools[block["name"]] = tools.get(block["name"], 0) + 1
    return {
        "exit_code": proc.returncode,
        "wall_seconds": round(seconds, 1),
        "model_reported": init.get("model"),
        "api_key_source": init.get("apiKeySource"),
        "result_subtype": result.get("subtype"),
        "is_error": result.get("is_error"),
        "num_turns": result.get("num_turns"),
        "duration_api_ms": result.get("duration_api_ms"),
        "total_cost_usd_list_price_estimate": result.get("total_cost_usd"),
        "usage": result.get("usage"),
        "tool_calls": tools,
        # Subscription window usage after the run: how runs per 5-hour window gets measured.
        "rate_limit": limits[-1] if limits else None,
    }


def grade(workspace: Path, run_dir: Path, task: dict, head: str) -> dict:
    graded = run_dir / "graded"
    shutil.copytree(workspace, graded, ignore=shutil.ignore_patterns(".git"))
    for path in task["test_files"]:
        blob = subprocess.run(
            ["git", "show", f"{head}:{path}"],
            cwd=BLACK,
            capture_output=True,
            check=False,
        )
        if blob.returncode == 0:
            (graded / path).parent.mkdir(parents=True, exist_ok=True)
            (graded / path).write_bytes(blob.stdout)
    out = run_dir / "grade"
    out.mkdir()
    sh(
        "nice",
        "-n",
        "10",
        "docker",
        "run",
        "--rm",
        "-v",
        f"{graded}:/repo",
        "-v",
        f"{out}:/out",
        TEST_IMAGE,
        check=False,
    )
    outcomes = junit_outcomes(out / "junit.xml")
    base = junit_outcomes(SPIKE_OUT / "head" / "junit.xml")
    p2p = {t for t, o in base.items() if o == "pass" and t not in ENV_EXCLUDED} - set(
        task["fail_to_pass"]
    )
    f2p_failed = [t for t in task["fail_to_pass"] if outcomes.get(t) != "pass"]
    p2p_failed = sorted(t for t in p2p if outcomes.get(t) != "pass")
    return {
        "suite_ran": bool(outcomes),
        "fail_to_pass_passed": len(task["fail_to_pass"]) - len(f2p_failed),
        "fail_to_pass_total": len(task["fail_to_pass"]),
        "fail_to_pass_failed": f2p_failed,
        "pass_to_pass_failed": p2p_failed,
        "resolved": bool(outcomes) and not f2p_failed and not p2p_failed,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pr", type=int)
    parser.add_argument("--model", required=True, help="full model ID, pinned")
    parser.add_argument("--max-turns", type=int, default=60)
    args = parser.parse_args()

    if os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit(
            "ANTHROPIC_API_KEY is set. Runs use the subscription only; unset it first."
        )
    report = json.loads((SPIKE_OUT / "report.json").read_text())
    task = next(t for t in report["tasks"] if t["number"] == args.pr)
    head = report["black_head"]

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_dir = RUNS / f"pr-{args.pr}-{stamp}"
    run_dir.mkdir(parents=True)
    workspace = run_dir / "workspace"
    shutil.copytree(WORK / "workspaces" / f"pr-{args.pr}", workspace, symlinks=True)

    prompt = PROMPT.format(issue=task_statement(args.pr))
    (run_dir / "prompt.txt").write_text(prompt)
    record = {
        "pr": args.pr,
        "model": args.model,
        "started_at": stamp,
        "black_head": head,
    }
    record["agent"] = run_agent(workspace, run_dir, prompt, args.model, args.max_turns)
    diff = sh("git", "diff", "--stat", cwd=workspace).stdout
    record["agent_diff_stat"] = diff.strip().splitlines()
    (run_dir / "agent.diff").write_text(sh("git", "diff", cwd=workspace).stdout)
    record["grade"] = grade(workspace, run_dir, task, head)
    (run_dir / "record.json").write_text(json.dumps(record, indent=2))
    print(json.dumps(record, indent=2))


if __name__ == "__main__":
    main()
