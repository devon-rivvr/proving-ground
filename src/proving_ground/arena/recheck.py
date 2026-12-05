"""Grading again the trials that failed only because they broke another test.

Such a trial passed every FAIL_TO_PASS test but broke a test that passed at its base
commit. A flaky test would fail it for nothing, so each one is graded again from its saved
diff in a fresh workspace, and recheck.jsonl records whether the same tests broke again.

This is a check, not a rescoring: the reports state how many failures reproduced and list
any that did not, and the outcome recorded in trials.jsonl stands.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from proving_ground.arena.experiment import Experiment
from proving_ground.arena.regrade import regrade_trial, scored_rows
from proving_ground.config import TARGETS


def broke_only_other_tests(row: dict[str, Any]) -> bool:
    return row["outcome"] == "agent_failure" and not row["fail_to_pass_failed"] and bool(row["pass_to_pass_failed"])


def recorded_failures(row: dict[str, Any]) -> list[str]:
    """The names of the other tests the trial broke, from its run record."""
    grade = json.loads((Path(row["run_dir"]) / "record.json").read_text())["grade"]
    return sorted(grade["pass_to_pass_failed"])


def recheck_experiment(experiment: Experiment, log: Any = print) -> list[dict[str, Any]]:
    target = TARGETS[experiment.target]
    rows = []
    for (task, arm, trial), row in sorted(scored_rows(experiment).items()):
        if not broke_only_other_tests(row):
            continue
        result = regrade_trial(target, row)
        recorded = recorded_failures(row)
        again = sorted(result["pass_to_pass_failed"])
        rows.append({
            "task": task,
            "arm": arm,
            "trial": trial,
            "run_dir": row["run_dir"],
            "recorded_pass_to_pass_failed": recorded,
            "recheck_pass_to_pass_failed": again,
            "recheck_fail_to_pass_failed": result["fail_to_pass_failed"],
            "recheck_resolved": result["resolved"],
            "reproduced": again == recorded and not result["fail_to_pass_failed"],
        })  # fmt: skip
        log(f"#{task} {arm} t{trial}: {'reproduced' if rows[-1]['reproduced'] else 'DID NOT REPRODUCE'}")
    write_recheck(experiment, rows)
    return rows


def write_recheck(experiment: Experiment, rows: list[dict[str, Any]]) -> None:
    (experiment.folder / "recheck.jsonl").write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))


def load_recheck(experiment: Experiment) -> list[dict[str, Any]] | None:
    path = experiment.folder / "recheck.jsonl"
    if not path.exists():
        return None
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def summary(rows: list[dict[str, Any]]) -> str:
    """One guardrail line for the report."""
    missed = [r for r in rows if not r["reproduced"]]
    line = (
        f"- Trials that failed only by breaking another test, graded again in a fresh workspace (`recheck.jsonl`): "
        f"{len(rows) - len(missed)} of {len(rows)} failed the same way."
    )
    if missed:
        line += " Did not reproduce: " + ", ".join(f"#{r['task']} {r['arm']} t{r['trial']}" for r in missed) + "."
    return line
