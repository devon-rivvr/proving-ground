"""Task definitions and baselines, stored as JSON under taskpacks/<target>/."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from proving_ground.config import Target


@dataclass
class Task:
    target: str
    number: int
    title: str
    merged_at: str
    merge_sha: str
    base_head: str  # the target's main commit the task is built on
    issue_number: int
    issue_title: str
    issue_body: str
    test_files: list[str]
    other_files: list[str]
    fail_to_pass: list[str] = field(default_factory=list)
    status: str = "invalid"  # valid or invalid
    problems: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)
    spec: dict[str, Any] | None = None  # filled in by the task statement check

    @property
    def statement(self) -> str:
        """What the agent is told: the issue the pull request closed."""
        return f"{self.issue_title}\n\n{self.issue_body}"


@dataclass
class Baseline:
    head: str
    passing: list[str]  # tests that pass on main, excluding environment failures
    seconds: float


def write_json(path: Path, data: Any) -> None:
    """Write through a temporary file and rename, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def save_task(target: Target, task: Task) -> None:
    write_json(target.pack / "tasks" / f"{task.number}.json", asdict(task))


def load_task(target: Target, number: int) -> Task:
    return Task(**json.loads((target.pack / "tasks" / f"{number}.json").read_text()))


def load_tasks(target: Target) -> list[Task]:
    paths = sorted((target.pack / "tasks").glob("*.json"), key=lambda p: int(p.stem))
    return [Task(**json.loads(p.read_text())) for p in paths]


def save_baseline(target: Target, baseline: Baseline) -> None:
    write_json(target.pack / "baseline.json", asdict(baseline))


def load_baseline(target: Target) -> Baseline:
    return Baseline(**json.loads((target.pack / "baseline.json").read_text()))
