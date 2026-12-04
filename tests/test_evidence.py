from pathlib import Path

from proving_ground.taskpack.evidence import collection_error, failure_messages, unit_failure

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite>
<testcase classname="tests.test_format" name="test_simple_format[case]">
  <failure message="AssertionError">assert actual == expected</failure>
  <system-err>Tree Diff:
--- expected tree
+++ actual tree
-NAME
--- expected
+++ actual
-x = 1
+x  =  1
</system-err>
</testcase>
<testcase classname="tests.test_black.BlackTestCase" name="test_message">
  <failure message="AssertionError: 'Cannot' != 'cannot'">E AssertionError: 'Cannot' != 'cannot'</failure>
</testcase>
<testcase classname="tests.test_black" name="test_ok"/>
<testcase classname="tests.dialects.test_clickhouse.TestClickhouse" name="test_clickhouse">
  <failure message="AssertionError">E   AssertionError: 'xor(0, 1)' != 'xor(xor(0, 1))'</failure>
  <system-out>--------------------------------- Captured Log ---------------------------------

--------------------------------- Captured Out ---------------------------------
uuuuuuuuuuuuuuu [  1%]
uuuuuuuuuuuuuuuuuuuuuuuu
--------------------------------- Captured Err ---------------------------------

</system-out>
</testcase>
</testsuite></testsuites>
"""


def test_failure_messages_keep_the_source_diff_not_the_tree_diff(tmp_path: Path) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    messages = failure_messages(junit)
    assert set(messages) == {
        "tests.test_format::test_simple_format[case]",
        "tests.test_black.BlackTestCase::test_message",
        "tests.dialects.test_clickhouse.TestClickhouse::test_clickhouse",
    }
    formatted = messages["tests.test_format::test_simple_format[case]"]
    assert "+x  =  1" in formatted and "expected tree" not in formatted
    assert "'Cannot' != 'cannot'" in messages["tests.test_black.BlackTestCase::test_message"]
    assert failure_messages(tmp_path / "missing.xml") == {}


def test_failure_messages_drop_empty_sections_and_progress_lines(tmp_path: Path) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(JUNIT)
    text = failure_messages(junit)["tests.dialects.test_clickhouse.TestClickhouse::test_clickhouse"]
    assert text == "E   AssertionError: 'xor(0, 1)' != 'xor(xor(0, 1))'"


def test_unit_failure_trims_long_output() -> None:
    text = unit_failure({"a": "x" * 10_000}, ["a", "b"])
    assert text.startswith("## a\n") and text.endswith("[truncated]") and len(text) < 6_100


def test_collection_error_stands_in_for_a_module_that_cannot_load() -> None:
    messages = {"::tests.test_blackd_format": "ModuleNotFoundError: No module named 'blackd.format'"}
    text = collection_error(messages, "tests.test_blackd_format::test_formats_files_in_place")
    assert text is not None and "No module named" in text
    assert collection_error(messages, "tests.test_black::test_x") is None
