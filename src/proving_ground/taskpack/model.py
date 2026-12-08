"""Task definitions and baselines, stored as JSON under taskpacks/<target>/."""

from __future__ import annotations

import fcntl
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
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
    base_head: str  # the commit the task starts from: the target's main, or the pull request's merge commit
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
    # The pinned test environment (proving_ground.env), or None for the target's default.
    env: str | None = None

    @property
    def statement(self) -> str:
        """What the agent is told: the issue the pull request closed."""
        return f"{self.issue_title}\n\n{self.issue_body}"


@dataclass
class Baseline:
    head: str
    passing: list[str]  # tests that pass at head, excluding environment failures
    seconds: float
    # Tests that fail at head. Main must have none; at a merge commit they are recorded
    # and are neither FAIL_TO_PASS nor PASS_TO_PASS.
    failing: list[str] = field(default_factory=list)
    env: str | None = None  # the environment the suite ran in; None for the target's default


def write_json(path: Path, data: Any) -> None:
    """Write through a temporary file and rename, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)


def save_task(target: Target, task: Task) -> None:
    write_json(target.pack / "tasks" / f"{task.number}.json", asdict(task))


@contextmanager
def pack_lock(target: Target) -> Iterator[None]:
    """Hold the pack's lock, so two commands never write the same task at once."""
    path = target.work / "locks" / f"{target.name}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def update_task(target: Target, number: int, change: Callable[[Task], None]) -> Task:
    """Read the task as stored now, apply one change, and save it, under the pack's lock.
    Commands that change part of a task use this, so they never write back a stale copy
    over another command's change."""
    with pack_lock(target):
        task = load_task(target, number)
        change(task)
        save_task(target, task)
    return task


def load_task(target: Target, number: int) -> Task:
    return Task(**json.loads((target.pack / "tasks" / f"{number}.json").read_text()))


def load_tasks(target: Target) -> list[Task]:
    paths = sorted((target.pack / "tasks").glob("*.json"), key=lambda p: int(p.stem))
    return [Task(**json.loads(p.read_text())) for p in paths]


def save_baseline(target: Target, baseline: Baseline) -> None:
    write_json(target.pack / "baseline.json", asdict(baseline))


def load_baseline(target: Target) -> Baseline:
    return Baseline(**json.loads((target.pack / "baseline.json").read_text()))


def commit_baseline_path(target: Target, head: str) -> Path:
    return target.pack / "baselines" / f"{head}.json"


def save_commit_baseline(target: Target, baseline: Baseline) -> None:
    write_json(commit_baseline_path(target, baseline.head), asdict(baseline))


def load_commit_baseline(target: Target, head: str) -> Baseline | None:
    path = commit_baseline_path(target, head)
    return Baseline(**json.loads(path.read_text())) if path.exists() else None


def load_task_baseline(target: Target, task: Task) -> Baseline:
    """The baseline of the commit the task starts from: its own, or the pack's main."""
    baseline = load_commit_baseline(target, task.base_head)
    if baseline is None and (target.pack / "baseline.json").exists():
        baseline = load_baseline(target)
    if baseline is None or baseline.head != task.base_head:
        raise ValueError(f"#{task.number} starts at {task.base_head[:12]}, which has no baseline")
    if baseline.env != task.env:
        raise ValueError(f"#{task.number} runs in environment {task.env}, its baseline in {baseline.env}")
    return baseline
