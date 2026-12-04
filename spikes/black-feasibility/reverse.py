"""Phase 0 feasibility spike: can merged psf/black PRs be reversed into tasks?

For each PR (Change2Task style), starting from today's main in a fresh worktree:
1. Agent workspace: reverse the whole PR (source, tests and docs), so nothing in the
   tree gives the answer away. CHANGES.md changes on almost every PR, so instead of
   patching it, the lines the PR added are removed.
2. No-op check: restore the PR's test files from main and run the suite. The PR's
   tests must fail (FAIL_TO_PASS), and nothing else may break.
3. Oracle check: restore the PR's other files from main. The tree must equal main
   (apart from CHANGES.md), and the PR's tests must pass.
4. Export: copy the agent tree into a fresh repository with one commit. The worktree
   itself must never reach the agent: its history holds the fix, and `git diff HEAD`
   shows exactly what was reversed.

Usage: uv run python spikes/black-feasibility/reverse.py 5779 5768 5744 5785 5687
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work"
BLACK = WORK / "black"
TASKS = WORK / "tasks"
WORKSPACES = WORK / "workspaces"
OUT = WORK / "out"
IMAGE = "pg-black-test"
CHANGELOG = "CHANGES.md"
# Needs black installed as a package (entry-point metadata), which the spike skips on purpose.
ENV_EXCLUDED = {"tests.test_schema::test_schema_entrypoint"}


def sh(
    *args: str, cwd: Path | None = None, check: bool = True
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, check=check, text=True, capture_output=True)


def run_suite(tree: Path, out: Path) -> tuple[dict[str, str], float]:
    """Run the suite in Docker and return {test id: outcome} and wall seconds."""
    out.mkdir(parents=True, exist_ok=True)
    junit = out / "junit.xml"
    junit.unlink(missing_ok=True)
    start = time.monotonic()
    sh(
        "nice",
        "-n",
        "10",
        "docker",
        "run",
        "--rm",
        "-v",
        f"{tree}:/repo",
        "-v",
        f"{out}:/out",
        IMAGE,
        check=False,
    )
    seconds = time.monotonic() - start
    if not junit.exists():
        return {}, seconds
    results: dict[str, str] = {}
    for case in ET.parse(junit).getroot().iter("testcase"):
        test_id = f"{case.get('classname')}::{case.get('name')}"
        if case.find("failure") is not None or case.find("error") is not None:
            results[test_id] = "fail"
        elif case.find("skipped") is not None:
            results[test_id] = "skip"
        else:
            results[test_id] = "pass"
    return results, seconds


def pr_meta(number: int) -> dict:
    raw = sh(
        "gh",
        "pr",
        "view",
        str(number),
        "-R",
        "psf/black",
        "--json",
        "number,title,mergedAt,mergeCommit,files",
    ).stdout
    meta = json.loads(raw)
    paths = [f["path"] for f in meta["files"]]
    return {
        "number": number,
        "title": meta["title"],
        "merged_at": meta["mergedAt"],
        "sha": meta["mergeCommit"]["oid"],
        "test_files": [p for p in paths if p.startswith("tests/")],
        "other_files": [
            p for p in paths if not p.startswith("tests/") and p != CHANGELOG
        ],
        "touches_changelog": CHANGELOG in paths,
    }


def linked_to_pr(test_id: str, test_files: list[str]) -> bool:
    """Is this test one the PR added or changed?

    Format tests are parametrized by case-file name (tests/data/cases/foo.py shows up
    as test_...[foo]); other tests live in the test modules the PR edited.
    """
    for path in test_files:
        stem = Path(path).stem
        module = path.removesuffix(".py").replace("/", ".")
        if f"[{stem}]" in test_id or f"[{stem}-" in test_id:
            return True
        if test_id.startswith((module + "::", module + ".")):
            return True
    return False


def drop_changelog_lines(tree: Path, sha: str) -> int:
    """Remove the lines the PR added to CHANGES.md, matched exactly. Returns lines removed."""
    diff = sh("git", "diff", f"{sha}^", sha, "--", CHANGELOG, cwd=BLACK).stdout
    added = [
        line[1:]
        for line in diff.splitlines()
        if line.startswith("+") and not line.startswith("+++") and line[1:].strip()
    ]
    path = tree / CHANGELOG
    lines = path.read_text().splitlines(keepends=True)
    removed = 0
    for target in added:
        for i, line in enumerate(lines):
            if line.rstrip("\n") == target:
                del lines[i]
                removed += 1
                break
    path.write_text("".join(lines))
    return removed


def export_workspace(tree: Path, number: int) -> Path:
    """Copy the tracked files of the agent tree into a new repository with no history."""
    dest = WORKSPACES / f"pr-{number}"
    sh("rm", "-rf", str(dest))
    dest.mkdir(parents=True)
    listed = sh(
        "git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=tree
    ).stdout
    # The index still lists files the reversal deleted; only copy what is on disk.
    files = "\0".join(f for f in listed.split("\0") if f and (tree / f).is_file())
    subprocess.run(
        ["rsync", "-a", "--from0", "--files-from=-", f"{tree}/", f"{dest}/"],
        input=files,
        text=True,
        check=True,
        capture_output=True,
    )
    sh("git", "init", "-q", "-b", "main", cwd=dest)
    # Force-add the exact list: black's test fixtures include nested .gitignore files.
    subprocess.run(
        ["git", "add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul"],
        cwd=dest,
        input=files,
        text=True,
        check=True,
        capture_output=True,
    )
    sh(
        "git",
        "-c",
        "user.name=taskpack",
        "-c",
        "user.email=taskpack@localhost",
        "commit",
        "-q",
        "-m",
        "Task workspace",
        cwd=dest,
    )
    return dest


def build_task(meta: dict, head: str, base_pass: set[str]) -> dict:
    number, sha = meta["number"], meta["sha"]
    tree = TASKS / f"pr-{number}"
    if tree.exists():
        sh("git", "worktree", "remove", "--force", str(tree), cwd=BLACK)
    sh("git", "worktree", "add", "--detach", str(tree), head, cwd=BLACK)
    entry: dict = {
        k: meta[k]
        for k in ("number", "title", "merged_at", "test_files", "other_files")
    }

    # 1. Agent workspace: everything the PR changed is reversed.
    diff = sh(
        "git", "diff", f"{sha}^", sha, "--", ".", f":!{CHANGELOG}", cwd=BLACK
    ).stdout
    patch = WORK / f"pr-{number}.patch"
    patch.write_text(diff)
    if (
        sh(
            "git", "apply", "-R", "--check", str(patch), cwd=tree, check=False
        ).returncode
        != 0
    ):
        entry["status"] = "reverse_failed"
        return entry
    sh("git", "apply", "-R", str(patch), cwd=tree)
    entry["changelog_lines_removed"] = (
        drop_changelog_lines(tree, sha) if meta["touches_changelog"] else 0
    )
    leaks = [
        p
        for p in meta["test_files"]
        if (tree / p).exists()
        and sh(
            "git", "diff", "--quiet", head, "--", p, cwd=tree, check=False
        ).returncode
        == 0
    ]
    entry["pr_tests_left_in_workspace"] = leaks

    # 2. No-op check: the PR's tests come back, the fix does not.
    present_at_head = [
        p
        for p in meta["test_files"]
        if sh("git", "cat-file", "-e", f"{head}:{p}", cwd=BLACK, check=False).returncode
        == 0
    ]
    sh("git", "checkout", head, "--", *present_at_head, cwd=tree)
    noop, noop_seconds = run_suite(tree, OUT / f"pr-{number}-noop")
    broken = {t for t in base_pass if noop.get(t) == "fail" and t not in ENV_EXCLUDED}
    f2p = sorted(t for t in broken if linked_to_pr(t, meta["test_files"]))
    entry["fail_to_pass"] = f2p
    entry["other_tests_broken"] = sorted(broken - set(f2p))

    # 3. Oracle check: the PR's other files come back too.
    restore = [
        p
        for p in meta["other_files"]
        if sh("git", "cat-file", "-e", f"{head}:{p}", cwd=BLACK, check=False).returncode
        == 0
    ]
    if restore:
        sh("git", "checkout", head, "--", *restore, cwd=tree)
    residue = sh(
        "git", "diff", "--name-only", head, "--", ".", f":!{CHANGELOG}", cwd=tree
    ).stdout.split()
    oracle, oracle_seconds = run_suite(tree, OUT / f"pr-{number}-oracle")
    entry["oracle_matches_main"] = not residue
    entry["oracle_f2p_pass"] = all(oracle.get(t) == "pass" for t in f2p)
    entry["oracle_regressions"] = sorted(
        t for t in base_pass if oracle.get(t) != "pass" and t not in ENV_EXCLUDED
    )
    entry["suite_seconds"] = round((noop_seconds + oracle_seconds) / 2, 1)
    entry["status"] = (
        "valid"
        if (
            f2p
            and not entry["other_tests_broken"]
            and not leaks
            and entry["oracle_matches_main"]
            and entry["oracle_f2p_pass"]
            and not entry["oracle_regressions"]
        )
        else "invalid"
    )

    # 4. Put the agent tree back and export it without history.
    sh("git", "apply", "-R", str(patch), cwd=tree)
    patch.unlink()
    dest = export_workspace(tree, number)
    commits = sh("git", "rev-list", "--count", "HEAD", cwd=dest).stdout.strip()
    entry["workspace_commits"] = int(commits)
    entry["workspace_has_sha"] = (
        sh("git", "cat-file", "-e", sha, cwd=dest, check=False).returncode == 0
    )
    return entry


def main(numbers: list[int]) -> None:
    head = sh("git", "rev-parse", "HEAD", cwd=BLACK).stdout.strip()
    baseline, base_seconds = run_suite(BLACK, OUT / "head")
    base_pass = {t for t, o in baseline.items() if o == "pass"}
    print(f"main {head[:8]}: {len(base_pass)} pass in {base_seconds:.1f}s")

    report = {
        "black_head": head,
        "baseline_seconds": round(base_seconds, 1),
        "baseline_pass": len(base_pass),
        "tasks": [],
    }
    for number in numbers:
        entry = build_task(pr_meta(number), head, base_pass)
        report["tasks"].append(entry)
        print(
            f"#{number} {entry['status']}: f2p={len(entry.get('fail_to_pass', []))} "
            f"other_broken={len(entry.get('other_tests_broken', []))} "
            f"leaks={len(entry.get('pr_tests_left_in_workspace', []))} "
            f"oracle_ok={entry.get('oracle_matches_main')}/{entry.get('oracle_f2p_pass')} "
            f"suite={entry.get('suite_seconds')}s "
            f"workspace_commits={entry.get('workspace_commits')} has_fix_sha={entry.get('workspace_has_sha')}"
        )

    (OUT / "report.json").write_text(json.dumps(report, indent=2))
    print(f"report: {OUT / 'report.json'}")


if __name__ == "__main__":
    main([int(n) for n in sys.argv[1:]])
