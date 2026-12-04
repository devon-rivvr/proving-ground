"""Test-level analysis: how often each FAIL_TO_PASS unit passes, by its task statement label.

If the task statement check means anything, agents should pass tests that the issue
specifies far more often than tests it does not, on the same model and the same runs.
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any

from proving_ground.config import TARGETS
from proving_ground.taskpack.model import load_task
from proving_ground.taskpack.report import unit_label


def failed_tests(row: dict[str, Any]) -> list[str] | None:
    """FAIL_TO_PASS tests that failed in a trial. Older rows lack the list; read the run record then."""
    if row.get("fail_to_pass_failed") is not None:
        return row["fail_to_pass_failed"]
    record = Path(row.get("run_dir", "")) / "record.json"
    if record.is_file():
        grade = json.loads(record.read_text()).get("grade") or {}
        return grade.get("fail_to_pass_failed")
    return None


def unit_outcomes(target_name: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per (scored trial, unit): task, arm, unit key, label, passed."""
    target = TARGETS[target_name]
    tasks: dict[int, Any] = {}
    out = []
    for row in rows:
        if row["outcome"] not in ("resolved", "agent_failure"):
            continue
        failed = failed_tests(row)
        if failed is None:
            continue
        task = tasks.setdefault(row["task"], load_task(target, row["task"]))
        for unit in task.spec["units"]:
            out.append(
                {
                    "task": row["task"],
                    "arm": row["arm"],
                    "unit": unit["key"],
                    "specified": unit_label(task, unit["key"]),
                    "passed": not set(unit["tests"]) & set(failed),
                }
            )
    return out


def pass_rate_by_label(outcomes: list[dict[str, Any]], arm: str) -> dict[bool, tuple[float, int, int]]:
    """label -> (mean over units of each unit's pass rate, units, unit-trials)."""
    result = {}
    for label in (True, False):
        per_unit: dict[tuple[int, str], list[bool]] = {}
        for o in outcomes:
            if o["arm"] == arm and o["specified"] == label:
                per_unit.setdefault((o["task"], o["unit"]), []).append(o["passed"])
        rates = [sum(v) / len(v) for v in per_unit.values()]
        result[label] = (
            statistics.fmean(rates) if rates else float("nan"),
            len(per_unit),
            sum(len(v) for v in per_unit.values()),
        )
    return result


def label_table(outcomes: list[dict[str, Any]], arms: list[str]) -> list[str]:
    """Markdown rows: per arm, pass rates of specified and not specified units."""

    def cell(rate: float, n_units: int, n_trials: int) -> str:
        shown = "n/a" if rate != rate else f"{rate * 100:.0f}%"  # noqa: PLR0124 (NaN check)
        return f"{shown} ({n_units}, {n_trials})"

    lines = [
        "| Arm | Specified units: pass rate (units, unit-trials) "
        "| Not specified units: pass rate (units, unit-trials) |",
        "| --- | --- | --- |",
    ]
    for arm in arms:
        by = pass_rate_by_label(outcomes, arm)
        lines.append(f"| {arm} | {cell(*by[True])} | {cell(*by[False])} |")
    return lines
