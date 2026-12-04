"""Measure a task statement judge prompt against the reviewed labels of the black-at-merge pack.

Usage: python spikes/judge-v3/run.py {dev,test} [--version spec-v3] [--score-only]

The pack's 79 valid tasks are split once, by a fixed seed, into a dev half (to look at
errors and change the prompt) and a test half (judged once, at the end). The truth for a
unit is its reviewed label (`unit_label`); spec-v2's labels are the ones stored in the
task files, which were made before the review.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from proving_ground.config import TARGETS
from proving_ground.taskpack.model import load_tasks
from proving_ground.taskpack.report import unit_label
from proving_ground.taskpack.spec import judge_units

HERE = Path(__file__).parent
SEED = 20261204
TARGET = TARGETS["black-at-merge"]


def split() -> dict[str, list[int]]:
    numbers = sorted(t.number for t in load_tasks(TARGET) if t.status == "valid")
    random.Random(SEED).shuffle(numbers)
    half = len(numbers) // 2 + 1
    return {"dev": sorted(numbers[:half]), "test": sorted(numbers[half:])}


def results_path(version: str, part: str) -> Path:
    return HERE / "results" / f"{version}-{part}.json"


def run(version: str, part: str) -> None:
    path = results_path(version, part)
    done = json.loads(path.read_text()) if path.exists() else {}
    tasks = {t.number: t for t in load_tasks(TARGET)}
    for number in split()[part]:
        if str(number) in done:
            continue
        judged = judge_units(TARGET, tasks[number], version)
        done[str(number)] = {u.key: label for u, label in judged}
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(done, indent=1) + "\n")
        print(number, sum(lb["specified"] for lb in done[str(number)].values()), "of", len(judged), flush=True)


def score(labels: dict[str, dict[str, bool]], part: str) -> dict:
    """Unit and task agreement of `labels` (task -> unit -> specified) with the reviewed labels."""
    tasks = {t.number: t for t in load_tasks(TARGET)}
    pairs, task_rows = [], []
    for number in split()[part]:
        task = tasks[number]
        truth = {u["key"]: unit_label(task, u["key"]) for u in task.spec["units"]}  # type: ignore[index]
        mine = labels[str(number)]
        pairs += [(truth[k], mine[k]) for k in truth]
        task_rows.append((number, all(truth.values()), all(mine[k] for k in truth)))
    n = len(pairs)
    agree = sum(t == m for t, m in pairs)
    p_t, p_m = sum(t for t, _ in pairs) / n, sum(m for _, m in pairs) / n
    expected = p_t * p_m + (1 - p_t) * (1 - p_m)
    return {
        "units": n,
        "unit_agreement": agree,
        "kappa": round((agree / n - expected) / (1 - expected), 3),
        "said_specified_truly_not": sum(m and not t for t, m in pairs),
        "said_not_truly_specified": sum(t and not m for t, m in pairs),
        "tasks": len(task_rows),
        "task_agreement": sum(t == m for _, t, m in task_rows),
        "let_in_unfair": sorted(n for n, t, m in task_rows if m and not t),
        "kept_out_fair": sorted(n for n, t, m in task_rows if t and not m),
    }


def stored_v2() -> dict[str, dict[str, bool]]:
    return {
        str(t.number): {u["key"]: u["specified"] for u in t.spec["units"]}  # type: ignore[index]
        for t in load_tasks(TARGET)
        if t.status == "valid"
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("part", choices=["dev", "test"])
    parser.add_argument("--version", default="spec-v3")
    parser.add_argument("--score-only", action="store_true")
    args = parser.parse_args()
    if not args.score_only:
        run(args.version, args.part)
    new = json.loads(results_path(args.version, args.part).read_text())
    labels = {t: {k: v["specified"] for k, v in units.items()} for t, units in new.items()}
    scores = {"spec-v2 (stored)": score(stored_v2(), args.part), args.version: score(labels, args.part)}
    print(json.dumps(scores, indent=1))


if __name__ == "__main__":
    main()
