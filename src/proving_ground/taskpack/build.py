"""Turn a merged pull request into a task by reversing it (Change2Task).

A target with base "main" reverses every pull request on one main commit. A target with
base "merge" reverses each on its own merge commit, as SWE-bench does: the code is as it
was when the pull request merged, so later changes cannot conflict with the reversal or
make the issue stale. Each such task gets its own baseline, run in a test environment
pinned to the merge date (proving_ground.env).

For each pull request, in a fresh worktree at the baseline commit:
1. Agent tree: reverse the whole pull request (source, tests and docs), so nothing in the
   tree gives the answer away. The changelog is not patched, because it conflicts on
   most pull requests; the lines the pull request added to it are removed instead.
2. No-op check: put the pull request's test files back and run the suite. Its tests
   must fail (FAIL_TO_PASS), and no other test may break.
3. Oracle check: put the rest back. The tree must equal main (apart from the changelog),
   and the whole suite must pass.
4. Leak check: no line the pull request introduced may remain in the agent tree.
5. Export: copy the agent tree into a new repository with one commit. The worktree never
   reaches the agent: its history holds the fix, and `git diff HEAD` shows the reversal.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from proving_ground import env as envs
from proving_ground import github
from proving_ground.config import Target
from proving_ground.shell import git_ok, sh, write_output
from proving_ground.suite import run_suite
from proving_ground.taskpack.model import Baseline, Task, load_commit_baseline, save_commit_baseline
from proving_ground.taskpack.testids import PrTests, is_test_module, module_paths, spec_file_linked, split_test_id

LEAK_MIN_LINE_LENGTH = 30


def make_baseline(target: Target) -> Baseline:
    head = sh("git", "rev-parse", "HEAD", cwd=target.clone).stdout.strip()
    out = target.work / "out" / target.name / "baseline"
    result = run_suite(
        envs.test_image(target, None), target.clone, out,
        timeout=target.suite_timeout_seconds, tests_prefix=target.tests_prefix,
    )  # fmt: skip
    if not result.ran:
        raise RuntimeError("the suite did not run on main")
    passing = sorted(t for t, o in result.outcomes.items() if o == "pass" and t not in target.env_excluded)
    failing = sorted(t for t, o in result.outcomes.items() if o == "fail" and t not in target.env_excluded)
    if failing:
        raise RuntimeError(f"tests fail on main: {failing}")
    return Baseline(head=head, passing=passing, seconds=round(result.seconds, 1))


def added_lines(diff: str) -> list[str]:
    return [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]


def drop_lines(text: str, lines: list[str]) -> tuple[str, int]:
    """Remove the first exact match of each non-blank line. Returns the text and lines removed."""
    kept = text.splitlines(keepends=True)
    removed = 0
    for target_line in lines:
        if not target_line.strip():
            continue
        for i, line in enumerate(kept):
            if line.rstrip("\n") == target_line:
                del kept[i]
                removed += 1
                break
    return "".join(kept), removed


def tracked_files(tree: Path) -> list[str]:
    """Files git knows about (tracked or untracked but not ignored) that exist on disk."""
    listed = sh("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", cwd=tree).stdout
    return [f for f in listed.split("\0") if f and (tree / f).is_file()]


def changed_lines_by_file(diff: str) -> dict[str, tuple[list[str], list[str]]]:
    """Map each file in a diff to (lines added, lines removed), stripped."""
    files: dict[str, tuple[list[str], list[str]]] = {}
    current: tuple[list[str], list[str]] | None = None
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            current = None
        elif line.startswith("+++ "):
            path = line[4:].removeprefix("b/")
            if path != "/dev/null":  # a deleted file keeps the entry its --- line opened
                current = files.setdefault(path, ([], []))
        elif line.startswith("--- "):
            old = line[4:].removeprefix("a/")
            if old != "/dev/null":
                current = files.setdefault(old, ([], []))
        elif current is not None and line.startswith("+"):
            current[0].append(line[1:].strip())
        elif current is not None and line.startswith("-"):
            current[1].append(line[1:].strip())
    return files


def leaked_lines(
    changes: dict[str, tuple[list[str], list[str]]], head: dict[str, str], agent: dict[str, str]
) -> list[str]:
    """Distinctive lines the pull request added that the reversal left behind.

    Reversing a pull request turns each file on main into: its lines, minus the lines the
    pull request added, plus the lines it removed. So in the agent tree each added line
    should appear exactly (count on main - times added + times removed) times. A line
    that appears more often than that is a leftover from the pull request. Counting per
    file keeps boilerplate that other changes added to the same file from counting.
    """
    leaks = set()
    for path, (added, removed) in changes.items():
        head_lines = [line.strip() for line in head.get(path, "").splitlines()]
        agent_lines = [line.strip() for line in agent.get(path, "").splitlines()]
        for line in set(added):
            if len(line) < LEAK_MIN_LINE_LENGTH:
                continue
            expected = max(head_lines.count(line) - added.count(line) + removed.count(line), 0)
            if agent_lines.count(line) > expected:
                leaks.add(line)
    return sorted(leaks)


def find_leaks(target: Target, tree: Path, sha: str, head: str) -> list[str]:
    changes = changed_lines_by_file(sh("git", "diff", f"{sha}^", sha, cwd=target.clone).stdout)
    head_text = {p: show_or_empty(target.clone, head, p) for p in changes}
    agent = {p: (tree / p).read_text(errors="ignore") for p in changes if (tree / p).is_file()}
    return leaked_lines(changes, head_text, agent)


def show_or_empty(clone: Path, rev: str, path: str) -> str:
    if not git_ok("cat-file", "-e", f"{rev}:{path}", cwd=clone):
        return ""
    blob = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=clone, capture_output=True, check=True)
    return blob.stdout.decode(errors="ignore")


def export_workspace(tree: Path, dest: Path) -> None:
    """Copy the agent tree into a new repository with one commit and no history."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    files = "\0".join(tracked_files(tree))
    subprocess.run(
        ["rsync", "-a", "--from0", "--files-from=-", f"{tree}/", f"{dest}/"],
        input=files, text=True, check=True, capture_output=True,
    )  # fmt: skip
    sh("git", "init", "-q", "-b", "main", cwd=dest)
    # Force-add the exact list: black's test fixtures include nested .gitignore files.
    sh("git", "add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul", cwd=dest, input=files)
    sh("git", "-c", "user.name=taskpack", "-c", "user.email=taskpack@localhost",
       "commit", "-q", "-m", "Task workspace", cwd=dest)  # fmt: skip


def statement_path(target: Target, number: int) -> Path:
    return target.pack / "statements" / f"{number}.json"


# A statement file whose "source" is this holds no statement yet: the task can be built
# and checked, but no experiment runs it (arena.batch refuses).
PENDING = "pending"


def file_statement(target: Target, number: int) -> dict:
    """A task statement prepared outside the harness: {"id", "title", "body"} and optionally
    "created_at" and "source" (where the text came from, or PENDING). The id is the ticket's
    key, such as ABC-123; its digits are the issue number."""
    path = statement_path(target, number)
    if not path.exists():
        raise ValueError(f"#{number} has no statement file ({path.name})")
    data = json.loads(path.read_text())
    digits = re.sub(r"\D", "", str(data["id"]))
    if not digits:
        raise ValueError(f"#{number}: statement id {data['id']!r} has no number")
    return {
        "number": int(digits), "title": data["title"], "body": data["body"],
        "createdAt": data.get("created_at", ""), "key": str(data["id"]), "source": data.get("source", ""),
    }  # fmt: skip


def new_task(target: Target, number: int, baseline: Baseline, pr: dict | None = None) -> Task:
    pr = pr or github.pull_request(target.repo, number)
    if target.statements == "file":
        iss = file_statement(target, number)
    else:
        issues = pr["closingIssuesReferences"]
        if len(issues) != 1:
            raise ValueError(f"#{number} closes {len(issues)} issues; a task needs exactly one")
        iss = github.issue(target.repo, issues[0]["number"])
    paths = [f["path"] for f in pr["files"]]
    details = {"author": pr["author"]["login"], "issue_created_at": iss["createdAt"]}
    if "key" in iss:
        details["ticket"] = iss["key"]
        details["statement_source"] = iss["source"]
    return Task(
        target=target.name,
        number=number,
        title=pr["title"],
        merged_at=pr["mergedAt"],
        merge_sha=pr["mergeCommit"]["oid"],
        base_head=baseline.head,
        issue_number=iss["number"],
        issue_title=iss["title"],
        issue_body=iss["body"],
        test_files=[p for p in paths if p.startswith(target.tests_prefix)],
        other_files=[p for p in paths if not p.startswith(target.tests_prefix) and p != target.changelog],
        details=details,
    )


def refresh_statement(target: Target, task: Task) -> bool:
    """Put the task's statement file into the task again. A changed statement voids the task
    statement check, whose labels judged the old text. Returns whether anything changed."""
    iss = file_statement(target, task.number)
    before = (task.issue_number, task.issue_title, task.issue_body, task.details.get("statement_source"))
    task.issue_number, task.issue_title, task.issue_body = iss["number"], iss["title"], iss["body"]
    task.details["ticket"], task.details["statement_source"] = iss["key"], iss["source"]
    task.details["issue_created_at"] = iss["createdAt"]
    changed = before != (task.issue_number, task.issue_title, task.issue_body, iss["source"])
    if changed and before[1:3] != (task.issue_title, task.issue_body):
        task.spec = None
    return changed


def without_changelog(target: Target) -> list[str]:
    """Pathspecs for the whole tree except the changelog, if the target keeps one."""
    return [".", f":!{target.changelog}"] if target.changelog else ["."]


def fix_patch(target: Target, sha: str) -> str:
    """The pull request's change, without the changelog, as a patch git can apply in reverse.
    Binary files (screenshots a pull request adds, say) are in it in full: without them git
    cannot apply the patch at all."""
    return sh("git", "diff", "--binary", f"{sha}^", sha, "--", *without_changelog(target), cwd=target.clone).stdout


def baseline_at(target: Target, sha: str, env: str) -> Baseline:
    """Run the suite at a commit in its environment. Failing tests are recorded, not fatal:
    they are neither FAIL_TO_PASS nor PASS_TO_PASS."""
    tree = target.work / "trees" / target.name / f"base-{sha[:12]}"
    if tree.exists():
        sh("git", "worktree", "remove", "--force", tree, cwd=target.clone)
    tree.parent.mkdir(parents=True, exist_ok=True)
    sh("git", "worktree", "add", "--detach", tree, sha, cwd=target.clone)
    try:
        out = target.work / "out" / target.name / f"base-{sha[:12]}"
        result = run_suite(
            envs.test_image(target, env), tree, out,
            timeout=target.suite_timeout_seconds, tests_prefix=target.tests_prefix,
        )  # fmt: skip
    finally:
        sh("git", "worktree", "remove", "--force", tree, cwd=target.clone, check=False)
    if not result.ran:
        why = "a test worker crashed" if result.crashed else "timed out" if result.timed_out else "no results"
        raise RuntimeError(f"the suite did not run at {sha[:12]} ({why})")
    passing = sorted(t for t, o in result.outcomes.items() if o == "pass" and t not in target.env_excluded)
    failing = sorted(t for t, o in result.outcomes.items() if o == "fail" and t not in target.env_excluded)
    return Baseline(head=sha, passing=passing, seconds=round(result.seconds, 1), failing=failing, env=env)


def commit_on_main(target: Target, number: int, sha: str) -> str:
    """The commit on the clone's main history that merged the pull request.

    Usually GitHub's merge commit. When main was rewritten after the merge, that commit is
    no longer on main, and main carries a copy of the fix whose subject ends in "(#number)";
    the task is built on the copy, so it sits in the history the repository actually has.
    """
    if git_ok("merge-base", "--is-ancestor", sha, "HEAD", cwd=target.clone):
        return sha
    log = sh("git", "log", "--format=%H", "--fixed-strings", f"--grep=(#{number})", "HEAD", cwd=target.clone)
    copies = log.stdout.split()
    if len(copies) != 1:
        raise ValueError(f"#{number}: merge commit {sha[:12]} is not on main, and main has {len(copies)} copies")
    return copies[0]


def build_at_merge(target: Target, number: int) -> Task:
    """Build the task at the pull request's own merge commit, in its pinned environment."""
    pr = github.pull_request(target.repo, number)
    github_sha = pr["mergeCommit"]["oid"]
    sha = commit_on_main(target, number, github_sha)
    if sha != github_sha:
        pr = pr | {"mergeCommit": {"oid": sha}}
    merged_at = pr["mergedAt"]
    env = envs.pin(target, sha, merged_at)
    envs.ensure_images(target, env)
    baseline = load_commit_baseline(target, sha)
    if baseline is None or baseline.env != env:  # none yet, or made in an environment since replaced
        baseline = baseline_at(target, sha, env)
        save_commit_baseline(target, baseline)
    task = build_task(target, number, baseline, env, pr=pr)
    task.details["failing_at_base"] = baseline.failing[:20]
    if sha != github_sha:
        task.details["github_merge_commit"] = github_sha  # not on main: see commit_on_main
    return task


def build_task(target: Target, number: int, baseline: Baseline, env: str | None = None, pr: dict | None = None) -> Task:
    task = new_task(target, number, baseline, pr)
    task.env = env
    image, timeout = envs.test_image(target, env), target.suite_timeout_seconds
    head, sha, clone = baseline.head, task.merge_sha, target.clone
    problems = task.problems
    if not git_ok("merge-base", "--is-ancestor", sha, head, cwd=clone):
        problems.append("not_on_main")
        return task

    tree = target.tree(number)
    if tree.exists():
        sh("git", "worktree", "remove", "--force", tree, cwd=clone)
    tree.parent.mkdir(parents=True, exist_ok=True)
    sh("git", "worktree", "add", "--detach", tree, head, cwd=clone)
    patch = tree.parent / f"pr-{number}.patch"
    try:
        # 1. Agent tree.
        write_output(patch, fix_patch(target, sha))
        # A clean reversal first; if later changes touched the same lines, a three-way
        # reversal. The no-op and oracle checks below hold either kind to the same bar.
        if git_ok("apply", "-R", "--check", str(patch), cwd=tree):
            sh("git", "apply", "-R", patch, cwd=tree)
            task.details["reverse_mode"] = "clean"
        elif git_ok("apply", "-R", "-3", str(patch), cwd=tree):
            sh("git", "reset", "-q", cwd=tree)  # -3 stages its result; keep it unstaged
            task.details["reverse_mode"] = "three_way"
        else:
            problems.append("reverse_failed")
            return task
        changelog_diff = (
            sh("git", "diff", f"{sha}^", sha, "--", target.changelog, cwd=clone).stdout if target.changelog else ""
        )
        if changelog_diff and (tree / target.changelog).exists():
            text, removed = drop_lines((tree / target.changelog).read_text(), added_lines(changelog_diff))
            (tree / target.changelog).write_text(text)
            task.details["changelog_lines_removed"] = removed

        # Keep a copy of the agent tree: the checks below change the worktree.
        agent_tree = tree.parent / f"pr-{number}-agent"
        if agent_tree.exists():
            shutil.rmtree(agent_tree)
        export_workspace(tree, agent_tree)

        # 4. Leak check, on the agent tree.
        leaks = find_leaks(target, tree, sha, head)
        task.details["leaked_lines"] = leaks[:20]
        if leaks:
            problems.append("leak")

        # Which tests the pull request owns: compare its test modules in the agent tree with main.
        modules = [p for p in task.test_files if is_test_module(p)]
        pr_tests = PrTests.from_texts(
            task.test_files,
            main={p: show_or_empty(clone, head, p) for p in modules},
            before_pr={p: (tree / p).read_text() if (tree / p).is_file() else "" for p in modules},
        )

        # 2. No-op check.
        at_head = [p for p in task.test_files if git_ok("cat-file", "-e", f"{head}:{p}", cwd=clone)]
        sh("git", "checkout", head, "--", *at_head, cwd=tree)
        out = target.work / "out" / target.name / f"pr-{number}"
        noop = run_suite(image, tree, out / "noop", timeout=timeout, tests_prefix=target.tests_prefix)
        broken = {t for t in baseline.passing if noop.outcomes.get(t) != "pass"}
        if target.stack == "node":
            prefix = target.tests_prefix
            task.fail_to_pass = sorted(t for t in broken if spec_file_linked(t, task.test_files, prefix))
        else:
            for test in broken:
                for path in module_paths(split_test_id(test)[0]):
                    if is_test_module(path) and (tree / path).is_file():
                        pr_tests.add_module(path, (tree / path).read_text())
                        break
            task.fail_to_pass = sorted(t for t in broken if pr_tests.linked(t))
        if noop.isolated:
            task.details["noop_crash_retried"] = noop.isolated
        other_broken = sorted(broken - set(task.fail_to_pass))
        task.details["other_tests_broken"] = other_broken[:20]
        if noop.timed_out or not noop.ran:
            problems.append("noop_suite_did_not_finish")
        elif not task.fail_to_pass:
            problems.append("no_fail_to_pass")
        if other_broken and noop.ran:
            problems.append("other_tests_broken")

        # 3. Oracle check.
        rest = [p for p in task.other_files if git_ok("cat-file", "-e", f"{head}:{p}", cwd=clone)]
        if rest:
            sh("git", "checkout", head, "--", *rest, cwd=tree)
        residue = sh("git", "diff", "--name-only", head, "--", *without_changelog(target), cwd=tree).stdout.split()
        if target.stack == "node" and not residue and head == sha:
            # The tree is the merge commit again, and the baseline ran the whole suite on that
            # commit in this environment, so its run is the oracle's: every test it counts as
            # passing passed there. A node suite takes minutes, so it is not run a second time.
            regressions, oracle_ran, oracle_seconds = [], True, baseline.seconds
            task.details["oracle"] = "the baseline's run of the same tree"
        else:
            oracle = run_suite(image, tree, out / "oracle", timeout=timeout, tests_prefix=target.tests_prefix)
            regressions = sorted(t for t in baseline.passing if oracle.outcomes.get(t) != "pass")
            oracle_ran, oracle_seconds = oracle.ran, oracle.seconds
            if oracle.isolated:
                task.details["oracle_crash_retried"] = oracle.isolated
        task.details["oracle_regressions"] = regressions[:20]
        task.details["suite_seconds"] = round(max(noop.seconds, oracle_seconds), 1)
        if residue:
            problems.append("oracle_differs_from_main")
        if regressions or not oracle_ran:
            problems.append("oracle_fails")

        # 5. Export the agent tree, saved before the checks changed the worktree.
        export_workspace(agent_tree, target.workspace(number))
    finally:
        patch.unlink(missing_ok=True)
        shutil.rmtree(tree.parent / f"pr-{number}-agent", ignore_errors=True)
        if tree.exists():
            sh("git", "worktree", "remove", "--force", tree, cwd=clone, check=False)

    task.status = "valid" if not problems else "invalid"
    return task
