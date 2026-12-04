"""Spike: how many of the pull requests whose reversal fails on today's main become
valid tasks when built at their own merge commit (the SWE-bench way)?

For each such pull request: run the suite at its merge commit to get a baseline, then
build the task with that commit as main. The pack is not changed; results go to
results.json next to this file. Run with: uv run python spikes/parent-commit/run.py

Merge commits before black's #5632 (2026-10-27) read pytest's deprecated
config.inicfg in tests/optional.py, and black turns warnings into errors, so their suite
crashes at start under the image's pytest 9.2. The spike runs every suite in an image
derived from the pack's that ignores only that warning (PYTEST_ADDOPTS), and records it
on each row. A real parent-commit mode would pin a pytest of the commit's time instead.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
import sys
from pathlib import Path

from proving_ground.config import BLACK as PACK_BLACK
from proving_ground.config import WORK
from proving_ground.shell import sh
from proving_ground.suite import run_suite
from proving_ground.taskpack.build import build_task
from proving_ground.taskpack.model import Baseline, load_tasks

HERE = Path(__file__).parent
PYTEST_FILTER = "-W ignore::pytest.PytestRemovedIn10Warning"
SPIKE_IMAGE = f"{PACK_BLACK.test_image.split(':')[0]}-spike-parent:latest"
BLACK = dataclasses.replace(PACK_BLACK, test_image=SPIKE_IMAGE)


def build_spike_image() -> None:
    dockerfile = f'FROM {PACK_BLACK.test_image}\nENV PYTEST_ADDOPTS="{PYTEST_FILTER}"\n'
    subprocess.run(["docker", "build", "-q", "-t", SPIKE_IMAGE, "-"], input=dockerfile, text=True, check=True)


def baseline_at(sha: str) -> tuple[Baseline, list[str]]:
    tree = WORK / "spike-parent" / f"base-{sha[:12]}"
    if tree.exists():
        sh("git", "worktree", "remove", "--force", tree, cwd=BLACK.clone)
    tree.parent.mkdir(parents=True, exist_ok=True)
    sh("git", "worktree", "add", "--detach", tree, sha, cwd=BLACK.clone)
    try:
        result = run_suite(SPIKE_IMAGE, tree, WORK / "spike-parent" / "out" / sha[:12])
    finally:
        sh("git", "worktree", "remove", "--force", tree, cwd=BLACK.clone, check=False)
    passing = sorted(t for t, o in result.outcomes.items() if o == "pass" and t not in BLACK.env_excluded)
    failing = sorted(t for t, o in result.outcomes.items() if o == "fail" and t not in BLACK.env_excluded)
    return Baseline(head=sha, passing=passing, seconds=round(result.seconds, 1)), failing


def main() -> None:
    numbers = [int(a) for a in sys.argv[1:]] or sorted(
        t.number for t in load_tasks(BLACK) if "reverse_failed" in t.problems
    )
    build_spike_image()
    out_path = HERE / "results.json"
    results = json.loads(out_path.read_text()) if out_path.exists() else {}
    # Rows from before the filter whose suite never started are measured again.
    results = {k: v for k, v in results.items() if "noop_suite_did_not_finish" not in v.get("problems", [])}
    for n in numbers:
        if str(n) in results:
            continue
        sha = next(t.merge_sha for t in load_tasks(BLACK) if t.number == n)
        try:
            baseline, failing_at_merge = baseline_at(sha)
            task = build_task(BLACK, n, baseline)
            row = {
                "merge_sha": sha,
                "tests_failing_at_merge": failing_at_merge[:10],
                "passing_at_merge": len(baseline.passing),
                "valid": not task.problems,
                "problems": task.problems,
                "fail_to_pass": len(task.fail_to_pass),
                "reverse_mode": task.details.get("reverse_mode"),
                "other_tests_broken": task.details.get("other_tests_broken"),
                "pytest_addopts": PYTEST_FILTER,
            }
        except Exception as e:  # record and continue: this is a measurement
            row = {"merge_sha": sha, "error": f"{type(e).__name__}: {e}"[:500], "pytest_addopts": PYTEST_FILTER}
        results[str(n)] = row
        out_path.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
        print(n, "valid" if row.get("valid") else row.get("problems") or row.get("error"), flush=True)


if __name__ == "__main__":
    main()
