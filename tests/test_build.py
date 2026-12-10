import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from proving_ground.config import SQLGLOT, Target
from proving_ground.taskpack.build import (
    added_lines,
    changed_lines_by_file,
    commit_on_main,
    drop_lines,
    fix_patch,
    leaked_lines,
)  # fmt: skip


def test_added_lines_skips_file_headers() -> None:
    diff = "--- a/CHANGES.md\n+++ b/CHANGES.md\n@@ -1 +1,2 @@\n context\n+- Fix a crash (#1)\n-old\n"
    assert added_lines(diff) == ["- Fix a crash (#1)"]


def test_drop_lines_removes_first_exact_match_and_ignores_blank_lines() -> None:
    text = "## Unreleased\n\n- Fix a crash (#1)\n- Fix a crash (#1)\n- Other\n"
    result, removed = drop_lines(text, ["- Fix a crash (#1)", "", "- Missing"])
    assert removed == 1
    assert result == "## Unreleased\n\n- Fix a crash (#1)\n- Other\n"


def test_changed_lines_by_file() -> None:
    diff = (
        "diff --git a/src/x.py b/src/x.py\n--- a/src/x.py\n+++ b/src/x.py\n@@ -1 +1 @@\n-old line\n+new line\n"
        "diff --git a/tests/new.py b/tests/new.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/tests/new.py\n@@ -0,0 +1 @@\n+  added\n"
        "diff --git a/old.py b/old.py\ndeleted file mode 100644\n--- a/old.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n"
    )
    assert changed_lines_by_file(diff) == {
        "src/x.py": (["new line"], ["old line"]),
        "tests/new.py": (["added"], []),
        "old.py": ([], ["gone"]),
    }


LONG = "root = Path(tempdir).resolve()  # a long enough line"


def test_no_leak_when_reversal_removed_the_added_copy() -> None:
    # Main has two copies: one from this pull request, one added later by another change.
    changes = {"tests/t.py": ([LONG], [])}
    head = {"tests/t.py": f"{LONG}\nx\n{LONG}\n"}
    assert leaked_lines(changes, head, {"tests/t.py": f"x\n{LONG}\n"}) == []


def test_leak_when_the_added_line_is_still_there() -> None:
    changes = {"tests/t.py": ([LONG], [])}
    head = {"tests/t.py": f"{LONG}\n"}
    assert leaked_lines(changes, head, {"tests/t.py": f"{LONG}\n"}) == [LONG]


def test_no_leak_when_the_pull_request_moved_a_line() -> None:
    changes = {"src/x.py": ([LONG], [LONG])}
    head = {"src/x.py": f"a\n{LONG}\n"}
    assert leaked_lines(changes, head, {"src/x.py": f"{LONG}\na\n"}) == []


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(cwd: Path, message: str, content: str = "") -> str:
    (cwd / "f.txt").write_text(message + content)
    git(cwd, "add", "f.txt")
    git(cwd, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", message)
    return git(cwd, "rev-parse", "HEAD")


def test_commit_on_main_finds_the_copy_of_a_rewritten_merge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    git(tmp_path, "init", "-q", "-b", "main")
    commit(tmp_path, "start")
    git(tmp_path, "checkout", "-q", "-b", "gone")
    off_main = commit(tmp_path, "fix: the bug (#7)", "as merged")  # GitHub's merge commit, later dropped from main
    git(tmp_path, "checkout", "-q", "main")
    on_main = commit(tmp_path, "fix: the bug (#7)", "as rewritten")  # main's copy of the fix
    assert on_main != off_main
    kept = commit(tmp_path, "other (#8)")
    monkeypatch.setattr(Target, "clone", property(lambda self: tmp_path))
    assert commit_on_main(SQLGLOT, 7, off_main) == on_main
    assert commit_on_main(SQLGLOT, 8, kept) == kept
    with pytest.raises(ValueError, match="0 copies"):
        commit_on_main(SQLGLOT, 9, off_main)


def test_a_fix_that_adds_a_binary_file_reverses(tmp_path: Path) -> None:
    target = replace(SQLGLOT, changelog="", root=tmp_path)
    clone = target.clone
    clone.mkdir(parents=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=clone, check=True, capture_output=True, text=True).stdout

    git("init", "-q")
    (clone / "a.txt").write_text("before\n")
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    (clone / "a.txt").write_text("after\n")
    (clone / "shot.png").write_bytes(bytes(range(256)) * 4)
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "fix")
    sha = git("rev-parse", "HEAD").strip()
    patch = tmp_path / "fix.patch"
    patch.write_text(fix_patch(target, sha))
    git("apply", "-R", str(patch))
    assert (clone / "a.txt").read_text() == "before\n"
    assert not (clone / "shot.png").exists()
