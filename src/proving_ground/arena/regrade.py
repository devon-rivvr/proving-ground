"""Grading again, with the whole tests folder reset, the trials that edited other tests.

Until commit 3c6a292 grading restored only the pull request's test files, so an agent
that edited another test kept that edit. This finds the settled trials graded that way
whose diff touches a test file outside their task, grades each again from its saved diff
with the current grading, and writes the outcome to regrade.jsonl next to trials.jsonl.

The pre-registered metric counts a trial as resolved only when every test that passes on
main still passes, and main's tests are the ones before the agent's edits. The regrade
is that definition applied correctly, so the reports score these trials with the strict
outcome (scored_rows). trials.jsonl is append-only and keeps the outcome first recorded.

A diff saved before new files were included in it leaves out files the agent created.
Grading discards everything under the tests folder anyway, so the regrade is exact
unless the agent created a new file outside it.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from proving_ground.arena.experiment import Experiment, final_rows, load_trials
from proving_ground.config import TARGETS, Target
from proving_ground.runner import diff_files, grade
from proving_ground.shell import decode, read_output
from proving_ground.taskpack.model import load_task, load_task_baseline


def edited_other_tests(files: list[str], task_test_files: list[str], tests_prefix: str) -> list[str]:
    own = set(task_test_files)
    return [f for f in files if f.startswith(tests_prefix) and f not in own]


def needs_regrade(target: Target, row: dict[str, Any]) -> list[str]:
    """The other test files a settled trial edited, if it was graded before the full reset."""
    if row["outcome"] not in ("resolved", "agent_failure") or row.get("tests_reset") == "all":
        return []
    run_dir = Path(row["run_dir"])
    diff = decode(read_output(run_dir / "agent.diff"))
    task = load_task(target, row["task"])
    return edited_other_tests(diff_files(diff), task.test_files, target.tests_prefix)


def regrade_trial(target: Target, row: dict[str, Any]) -> dict[str, Any]:
    run_dir = Path(row["run_dir"])
    task = load_task(target, row["task"])
    out = target.runs().parent / "regrade" / run_dir.name
    shutil.rmtree(out, ignore_errors=True)
    tree = out / "workspace"
    shutil.copytree(target.workspace(task.number), tree, symlinks=True)
    diff = read_output(run_dir / "agent.diff")
    if diff:
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=tree, input=diff, check=True)
    result = grade(target, task, load_task_baseline(target, task), tree, out)
    shutil.rmtree(tree, ignore_errors=True)
    shutil.rmtree(out / "graded", ignore_errors=True)
    return result


def regrade_experiment(experiment: Experiment, log: Any = print) -> list[dict[str, Any]]:
    target = TARGETS[experiment.target]
    rows = []
    for (task, arm, trial), row in sorted(final_rows(experiment, load_trials(experiment)).items()):
        edited = needs_regrade(target, row)
        if not edited:
            continue
        result = regrade_trial(target, row)
        rows.append({
            "task": task,
            "arm": arm,
            "trial": trial,
            "run_dir": row["run_dir"],
            "edited_other_tests": edited,
            "outcome": row["outcome"],
            "strict_resolved": result["resolved"],
            "strict_suite_ran": result["suite_ran"],
            "strict_fail_to_pass_failed": result["fail_to_pass_failed"],
            "strict_pass_to_pass_failed": result["pass_to_pass_failed"],
        })  # fmt: skip
        log(f"#{task} {arm} t{trial}: {row['outcome']} -> strict resolved={result['resolved']}")
    (experiment.folder / "regrade.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    return rows


def load_regrade(experiment: Experiment) -> list[dict[str, Any]] | None:
    path = experiment.folder / "regrade.jsonl"
    if not path.exists():
        return None
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def changed(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["strict_resolved"] != (r["outcome"] == "resolved")]


def apply(settled: dict[tuple[int, str, int], dict[str, Any]], checked: list[dict[str, Any]] | None) -> dict:
    """The settled rows with each regraded trial's strict outcome and test results.
    The outcome first recorded stays under recorded_outcome."""
    out = dict(settled)
    for r in checked or []:
        cell = (r["task"], r["arm"], r["trial"])
        if cell not in out or not r["strict_suite_ran"]:
            continue
        out[cell] = out[cell] | {
            "outcome": "resolved" if r["strict_resolved"] else "agent_failure",
            "recorded_outcome": out[cell]["outcome"],
            "fail_to_pass_failed": r["strict_fail_to_pass_failed"],
            "pass_to_pass_failed": r["strict_pass_to_pass_failed"],
        }
    return out


def scored_rows(experiment: Experiment) -> dict[tuple[int, str, int], dict[str, Any]]:
    """The row that settles each cell, with the regrade applied: what every report scores."""
    return apply(final_rows(experiment, load_trials(experiment)), load_regrade(experiment))
