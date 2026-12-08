"""The blind review of a pack's task statement labels, as three steps.

1. `assign`: split the judged units of a pack between two blind reviewers, by task, and
   write each task's review packet (what the judge saw, without its label).
2. `disagreements`: after the reviewers have written labels-A.json and labels-B.json,
   collect every unit where a reviewer and the judge differ, in two halves for two
   settlers, each with both labels and reasons and the packet to check them against.
3. `apply`: after the settlers have written settled-1.json and settled-2.json, record a
   decision for every reviewed unit in the task files (`spec.review`), and report how
   often the judge agreed with the review.

The files live in one folder (by default <work>/review/<target>). The reviewers' and
settlers' prompts are in the pack's review README; this module only moves labels around.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from proving_ground.config import Target
from proving_ground.env import test_image
from proving_ground.taskpack import report, spec
from proving_ground.taskpack.model import Task, load_tasks, update_task

AGREED = "Blind reviewer agreed with the judge."
HALVES = ("A", "B")
SETTLERS = ("1", "2")

Assignment = dict[str, list[str]]  # task number -> unit keys
Labels = dict[str, dict[str, dict[str, Any]]]  # task number -> unit key -> {"specified", "reason" or "note"}


def folder(target: Target) -> Path:
    return target.work / "review" / target.name


def to_review(tasks: list[Task]) -> list[Task]:
    """Judged valid tasks with at least one unit no person has reviewed yet."""
    out = []
    for task in sorted(tasks, key=lambda t: t.number):
        if task.status != "valid" or task.spec is None:
            continue
        reviewed = (task.spec.get("review") or {}).get("overrides", {})
        if any(u["key"] not in reviewed for u in task.spec["units"]):
            out.append(task)
    return out


def split(sizes: dict[str, int]) -> tuple[list[str], list[str]]:
    """Two groups of keys with close totals: largest first, each to the smaller group."""
    groups: tuple[list[str], list[str]] = ([], [])
    totals = [0, 0]
    for key in sorted(sizes, key=lambda k: (-sizes[k], int(k))):
        i = 0 if totals[0] <= totals[1] else 1
        groups[i].append(key)
        totals[i] += sizes[key]
    return sorted(groups[0], key=int), sorted(groups[1], key=int)


def assign(target: Target, out: Path) -> dict[str, Assignment]:
    tasks = to_review(load_tasks(target))
    units = {
        str(t.number): [
            u["key"]
            for u in t.spec["units"]  # type: ignore[index]
            if u["key"] not in ((t.spec.get("review") or {}).get("overrides", {}))  # type: ignore[union-attr]
        ]
        for t in tasks
    }
    halves = split({k: len(v) for k, v in units.items()})
    (out / "packets").mkdir(parents=True, exist_ok=True)
    for task in tasks:
        (out / "packets" / f"{task.number}.md").write_text(spec.review_packet(target, task) + "\n")
    assignments = {}
    for name, keys in zip(HALVES, halves, strict=True):
        assignments[name] = {k: units[k] for k in keys}
        write_json(out / f"assignment-{name}.json", assignments[name])
    return assignments


def load_assignments(out: Path) -> Assignment:
    merged: Assignment = {}
    for name in HALVES:
        merged.update(json.loads((out / f"assignment-{name}.json").read_text()))
    return merged


def load_labels(out: Path, prefix: str, names: tuple[str, ...]) -> Labels:
    merged: Labels = {}
    for name in names:
        for task, units in json.loads((out / f"{prefix}-{name}.json").read_text()).items():
            merged.setdefault(task, {}).update(units)
    return merged


def check_complete(expected: Assignment, got: Labels, what: str) -> None:
    for task, keys in expected.items():
        missing = set(keys) - set(got.get(task, {}))
        extra = set(got.get(task, {})) - set(keys)
        if missing or extra:
            raise ValueError(f"{what} for #{task}: missing {sorted(missing)}, unexpected {sorted(extra)}")


def judge_labels(tasks: list[Task]) -> dict[str, dict[str, dict[str, Any]]]:
    return {str(t.number): {u["key"]: u for u in t.spec["units"]} for t in tasks if t.spec is not None}


def earlier_reviews(tasks: list[Task]) -> dict[str, dict[str, bool]]:
    """Units a person or an earlier review already decided, which this review leaves alone."""
    return {
        str(t.number): {k: bool(o["specified"]) for k, o in (t.spec.get("review") or {}).get("overrides", {}).items()}
        for t in tasks
        if t.spec is not None
    }


def disagreements(target: Target, out: Path) -> dict[str, dict[str, Any]]:
    expected = load_assignments(out)
    reviewed = load_labels(out, "labels", HALVES)
    check_complete(expected, reviewed, "blind labels")
    tasks = {str(t.number): t for t in load_tasks(target)}
    judged = judge_labels(list(tasks.values()))
    found: dict[str, dict[str, Any]] = {}
    for task, keys in expected.items():
        units = {}
        for key in keys:
            judge, reviewer = judged[task][key], reviewed[task][key]
            if bool(judge["specified"]) != bool(reviewer["specified"]):
                units[key] = {
                    "judge": {"specified": judge["specified"], "reason": judge.get("reason", "")},
                    "reviewer": {"specified": reviewer["specified"], "reason": reviewer.get("reason", "")},
                }
        if units:
            found[task] = {
                "image": test_image(target, tasks[task].env),
                "workspace": str(target.workspace(int(task))),
                "packet": str(out / "packets" / f"{task}.md"),
                "units": units,
            }
    halves = split({task: len(v["units"]) for task, v in found.items()})
    for name, keys in zip(SETTLERS, halves, strict=True):
        write_json(out / f"disagreements-{name}.json", {k: found[k] for k in keys})
    return found


def decide(
    assigned: Assignment, judged: dict[str, dict[str, dict[str, Any]]], reviewed: Labels, settled: Labels
) -> dict[str, dict[str, tuple[bool, str]]]:
    """The reviewed label and its note for every assigned unit: the blind reviewer's where it
    agrees with the judge, the settler's where they differ."""
    decisions: dict[str, dict[str, tuple[bool, str]]] = {}
    for task, keys in assigned.items():
        for key in keys:
            judge = bool(judged[task][key]["specified"])
            if bool(reviewed[task][key]["specified"]) == judge:
                decisions.setdefault(task, {})[key] = (judge, AGREED)
                continue
            truth = bool(settled[task][key]["specified"])
            side = "the judge" if truth == judge else "the blind reviewer"
            decisions.setdefault(task, {})[key] = (truth, f"Settled for {side}: {settled[task][key]['note']}")
    return decisions


def apply(target: Target, out: Path) -> dict[str, Any]:
    """Record a decision for every assigned unit, and return the agreement figures."""
    assigned = load_assignments(out)
    reviewed = load_labels(out, "labels", HALVES)
    check_complete(assigned, reviewed, "blind labels")
    disputed: Assignment = {}
    for name in SETTLERS:
        for task, v in json.loads((out / f"disagreements-{name}.json").read_text()).items():
            disputed[task] = list(v["units"])
    settled = load_labels(out, "settled", SETTLERS)
    check_complete(disputed, settled, "settlements")
    tasks = load_tasks(target)
    judged = judge_labels(tasks)
    earlier = earlier_reviews(tasks)
    decisions = decide(assigned, judged, reviewed, settled)
    for task, units in decisions.items():

        def record(t: Task, units: dict[str, tuple[bool, str]] = units) -> None:
            for key, (truth, note) in units.items():
                report.set_review(t, key, truth, "claude", note)

        update_task(target, int(task), record)
    return agreement(judged, decisions, earlier)


def agreement(
    judged: dict[str, dict[str, dict[str, Any]]],
    decisions: dict[str, dict[str, tuple[bool, str]]],
    earlier: dict[str, dict[str, bool]] | None = None,
) -> dict[str, Any]:
    """How the judge's labels compare with this review's: units, Cohen's kappa, and tasks
    whose full-specification verdict agrees, lets an unfair task in or keeps a fair one out.
    A unit decided before this review counts with that decision."""
    earlier = earlier or {}
    pairs = [
        (bool(judged[t][k]["specified"]), truth) for t, units in decisions.items() for k, (truth, _) in units.items()
    ]
    n = len(pairs)
    agree = sum(j == r for j, r in pairs)
    p_judge = sum(j for j, _ in pairs) / n
    p_review = sum(r for _, r in pairs) / n
    chance = p_judge * p_review + (1 - p_judge) * (1 - p_review)
    kappa = (agree / n - chance) / (1 - chance) if chance < 1 else 1.0
    let_in, kept_out = [], []
    for task, units in decisions.items():
        judge_full = all(bool(u["specified"]) for u in judged[task].values())
        truth = {k: earlier.get(task, {}).get(k, bool(u["specified"])) for k, u in judged[task].items()}
        truth.update({k: label for k, (label, _) in units.items()})
        truth_full = all(truth.values())
        if judge_full and not truth_full:
            let_in.append(int(task))
        elif truth_full and not judge_full:
            kept_out.append(int(task))
    return {
        "units": n,
        "agreeing": agree,
        "kappa": round(kappa, 2),
        "tasks": len(decisions),
        "tasks_agreeing": len(decisions) - len(let_in) - len(kept_out),
        "unfair_let_in": sorted(let_in),
        "fair_kept_out": sorted(kept_out),
    }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
