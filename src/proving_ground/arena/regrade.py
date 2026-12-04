"""Grading again, with the whole tests folder reset, the trials that edited other tests.

Until commit 3c6a292 grading restored only the pull request's test files, so an agent
that edited another test kept that edit. This finds the settled trials graded that way
whose diff touches a test file outside their task, grades each again from its saved diff
with the current grading, and writes the outcome to regrade.jsonl next to trials.jsonl.
The report counts the trials whose outcome would change.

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
from proving_ground.taskpack.model import load_baseline, load_task


def edited_other_tests(files: list[str], task_test_files: list[str], tests_prefix: str) -> list[str]:
    own = set(task_test_files)
    return [f for f in files if f.startswith(tests_prefix) and f not in own]


def needs_regrade(target: Target, row: dict[str, Any]) -> list[str]:
    """The other test files a settled trial edited, if it was graded before the full reset."""
    if row["outcome"] not in ("resolved", "agent_failure") or row.get("tests_reset") == "all":
        return []
    run_dir = Path(row["run_dir"])
    diff = (run_dir / "agent.diff").read_text()
    task = load_task(target, row["task"])
    return edited_other_tests(diff_files(diff), task.test_files, target.tests_prefix)


def regrade_trial(target: Target, row: dict[str, Any]) -> dict[str, Any]:
    run_dir = Path(row["run_dir"])
    task = load_task(target, row["task"])
    out = target.runs().parent / "regrade" / run_dir.name
    shutil.rmtree(out, ignore_errors=True)
    tree = out / "workspace"
    shutil.copytree(target.workspace(task.number), tree, symlinks=True)
    diff = (run_dir / "agent.diff").read_text()
    if diff:
        subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=tree, input=diff, text=True, check=True)
    result = grade(target, task, load_baseline(target), tree, out)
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
