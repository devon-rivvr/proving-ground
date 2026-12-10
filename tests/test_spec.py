import subprocess
from pathlib import Path

from proving_ground.config import Target
from proving_ground.taskpack.model import Task
from proving_ground.taskpack.spec import (
    data_files_for,
    function_literals,
    function_source,
    node_units_for,
    strings_not_in_issue,
)

MODULE = """
import pytest


@pytest.mark.parametrize("name", ["a", "b"])
def test_top(name: str) -> None:
    assert name


class BlackTestCase:
    def helper(self) -> None:
        pass

    def test_method(self) -> None:
        assert True
"""


def test_function_source_includes_decorators() -> None:
    source = function_source(MODULE, None, "test_top")
    assert source is not None
    assert source.startswith('@pytest.mark.parametrize("name", ["a", "b"])')
    assert source.endswith("    assert name")


def test_function_source_finds_methods_and_reports_missing() -> None:
    assert (
        function_source(MODULE, "BlackTestCase", "test_method")
        == "    def test_method(self) -> None:\n        assert True"
    )
    assert function_source(MODULE, "BlackTestCase", "test_missing") is None
    assert function_source(MODULE, "NoSuchClass", "test_method") is None


def test_data_files_for_matches_stem_exactly_or_with_params() -> None:
    files = ["tests/test_black.py", "tests/data/cases/doctest_tabs.py"]
    assert data_files_for("doctest_tabs", files, set()) == ["tests/data/cases/doctest_tabs.py"]
    assert data_files_for("doctest_tabs-18-False", files, set()) == ["tests/data/cases/doctest_tabs.py"]
    assert data_files_for("doctest_tabs_more", files, set()) == []
    assert data_files_for(None, files, {"assert"}) == []


OPTIMIZER = '''
class TestOptimizer:
    def test_simplify(self):
        self.check_file("simplify", simplify, schema=self.schema)
        self.check_file("tpc-ds/tpc-ds", optimize)
        sql = """
SELECT 1
"""
'''


def test_data_files_for_reads_fixture_names_in_the_test_function() -> None:
    files = [
        "tests/test_optimizer.py",
        "tests/fixtures/optimizer/simplify.sql",
        "tests/fixtures/optimizer/tpc-ds/tpc-ds.sql",
        "tests/fixtures/optimizer/optimizer.sql",
    ]
    # The multi-line string at column 0 is why literals come from the parsed module.
    literals = function_literals(OPTIMIZER, "TestOptimizer", "test_simplify")
    assert data_files_for(None, files, literals) == [
        "tests/fixtures/optimizer/simplify.sql",
        "tests/fixtures/optimizer/tpc-ds/tpc-ds.sql",
    ]
    assert function_literals(OPTIMIZER, "TestOptimizer", "test_missing") == set()


def test_strings_not_in_issue_flags_new_messages_only() -> None:
    diff = (
        "--- a\n+++ b\n"
        '+    assert "Aborting..." in result.stderr\n'
        '+    assert "Aborted!" in result.stderr\n'
        '+    assert "the issue says this" in out\n'
        '+    name = f"py3{minor + 1} target"\n'
        '+    x = "short"\n'
        ' unchanged = "Unchanged line here."\n'
    )
    flagged = strings_not_in_issue(diff, statement="black should say the issue says this", source='err("Aborted!")')
    assert flagged == ["Aborting..."]


def node_target(root: Path) -> Target:
    return Target(
        name="app", repo="org/app", test_image="pg-app-test", changelog="", source_prefix="src/",
        tests_prefix="tests/", env_excluded=frozenset(), base="merge", stack="node",
        test_command="npx run-tests", statements="file", statement_kind="ticket", root=root,
    )  # fmt: skip


def test_a_binary_test_support_file_is_named_not_pasted_into_the_judge_prompt(tmp_path: Path) -> None:
    target = node_target(tmp_path)
    clone = target.clone
    clone.mkdir(parents=True)

    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=clone, check=True, capture_output=True, text=True).stdout

    spec = "tests/logic/export.spec.ts"
    shot = "tests/storybook/__screenshots__/export.png"
    helper = "tests/logic/helpers.ts"
    git("init", "-q")
    for path, content in ((spec, b"test('exports', () => {});\n"), (shot, bytes(range(256)) * 4),
                          (helper, b"export const seed = 1;\n")):  # fmt: skip
        (clone / path).parent.mkdir(parents=True, exist_ok=True)
        (clone / path).write_bytes(content)
    (clone / "src").mkdir()
    git("add", ".")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "fix")
    task = Task(
        target="app", number=7, title="t", merged_at="", merge_sha="", base_head=git("rev-parse", "HEAD").strip(),
        issue_number=7, issue_title="Export", issue_body="", test_files=[spec, shot, helper], other_files=[],
        fail_to_pass=[f"{spec}::exports"],
    )  # fmt: skip
    target.workspace(task.number).mkdir(parents=True)
    (unit,) = node_units_for(target, task)
    for text in (unit.source, unit.change):
        text.encode("utf-8")
    assert f"// Test support file: {shot} (binary, not shown)" in unit.source
    assert f"Binary test support file changed: {shot}" in unit.change
    assert "export const seed = 1;" in unit.source and "+export const seed = 1;" in unit.change
