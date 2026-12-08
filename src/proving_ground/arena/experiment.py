"""Experiments: a frozen design, a randomized schedule and an append-only table of trials.

Each experiment lives in <experiments>/<name>/, where <experiments> is this repository's
experiments/ folder, or a private target's own (config.Target.experiments):
- experiment.json: the design, frozen before the first trial (arms, tasks, trials, seed,
  limits and the pre-registered analysis settings).
- preregistration.md: the hypothesis, primary metric, guardrails and decision rule, in words.
- trials.jsonl: one row per trial attempt, appended as trials finish.
- results.md: generated from trials.jsonl; never edited by hand.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from proving_ground.config import EXPERIMENTS
from proving_ground.runner import EFFORT_LEVELS
from proving_ground.taskpack import rewrite

STATEMENTS = ("issue", rewrite.VERSION)


@dataclass(frozen=True)
class Arm:
    name: str
    model: str
    # The --effort level. None passes no flag: the pinned CLI then runs at "medium"
    # (see runner.EFFORT_LEVELS). e001 and e002 set none.
    effort: str | None = None
    # What the agent is told: "issue", the issue as written, or a rewrite version from
    # taskpack.rewrite (its rewritten issue, from the pack's rewrites/<version>/ folder).
    statement: str = "issue"

    def __post_init__(self) -> None:
        if self.effort is not None and self.effort not in EFFORT_LEVELS:
            raise ValueError(f"arm {self.name}: unknown effort level {self.effort!r}")
        if self.statement not in STATEMENTS:
            raise ValueError(f"arm {self.name}: unknown statement {self.statement!r}")

    @property
    def effort_label(self) -> str:
        return self.effort or "not set (CLI default: medium)"


@dataclass
class Experiment:
    name: str
    target: str
    tasks: list[int]
    arms: list[Arm]
    baseline_arm: str
    trials: int
    seed: int
    max_turns: int = 60
    trial_timeout_seconds: int = 1800
    infra_retries: int = 2
    # "open" (e001) or "api_only": see config.NETWORK_MODES.
    network: str = "open"
    # Pause when the 5-hour window passes this share; stop when the 7-day window does.
    five_hour_max: float = 0.6
    seven_day_max: float = 0.25
    # Pre-registered analysis settings.
    alpha: float = 0.05
    power: float = 0.8
    assumed_sd: float = 0.4  # sd of per-task paired differences, assumed for the planned MDE
    bootstrap_resamples: int = 10_000
    notes: dict[str, Any] = field(default_factory=dict)
    # The folder that holds this experiment's folder; not part of the design.
    experiments_dir: Path = field(default=EXPERIMENTS, repr=False, compare=False)

    @property
    def folder(self) -> Path:
        return self.experiments_dir / self.name

    def arm(self, name: str) -> Arm:
        return next(a for a in self.arms if a.name == name)

    def schedule(self) -> list[tuple[int, str, int]]:
        """Every (task, arm, trial) in a seeded random order, so arms share conditions over time."""
        cells = [(t, a.name, i) for t in self.tasks for a in self.arms for i in range(1, self.trials + 1)]
        random.Random(self.seed).shuffle(cells)
        return cells


def load_experiment(name: str, experiments_dir: Path = EXPERIMENTS) -> Experiment:
    data = json.loads((experiments_dir / name / "experiment.json").read_text())
    data["arms"] = [Arm(**a) for a in data["arms"]]
    return Experiment(**data, experiments_dir=experiments_dir)


def load_trials(experiment: Experiment) -> list[dict[str, Any]]:
    path = experiment.folder / "trials.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_trial(experiment: Experiment, row: dict[str, Any]) -> None:
    with (experiment.folder / "trials.jsonl").open("a") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")


def final_rows(experiment: Experiment, rows: list[dict[str, Any]]) -> dict[tuple[int, str, int], dict[str, Any]]:
    """The row that settles each cell: the first non-infrastructure attempt, if any.

    A cell whose attempts were all infrastructure failures settles as excluded once it
    has used its retries; until then it is still open.
    """
    by_cell: dict[tuple[int, str, int], list[dict[str, Any]]] = {}
    for row in rows:
        by_cell.setdefault((row["task"], row["arm"], row["trial"]), []).append(row)
    settled = {}
    for cell, attempts in by_cell.items():
        done = next((r for r in attempts if r["outcome"] != "infra_failure"), None)
        if done is not None:
            settled[cell] = done
        elif len(attempts) > experiment.infra_retries:
            settled[cell] = attempts[-1] | {"outcome": "excluded"}
    return settled
