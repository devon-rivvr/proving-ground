from proving_ground.taskpack.build import added_lines, changed_lines_by_file, drop_lines, leaked_lines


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
