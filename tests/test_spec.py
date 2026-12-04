from proving_ground.taskpack.spec import data_files_for, function_literals, function_source, strings_not_in_issue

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
