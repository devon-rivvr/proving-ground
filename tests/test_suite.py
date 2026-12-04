from pathlib import Path

from proving_ground.suite import parse_junit

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase classname="tests.test_a" name="test_pass" />
  <testcase classname="tests.test_a" name="test_fail"><failure message="boom" /></testcase>
  <testcase classname="tests.test_a.Case" name="test_error"><error message="setup" /></testcase>
  <testcase classname="tests.test_b" name="test_skip[x]"><skipped message="no" /></testcase>
</testsuite></testsuites>
"""


def test_parse_junit(tmp_path: Path) -> None:
    path = tmp_path / "junit.xml"
    path.write_text(JUNIT)
    assert parse_junit(path) == {
        "tests.test_a::test_pass": "pass",
        "tests.test_a::test_fail": "fail",
        "tests.test_a.Case::test_error": "fail",
        "tests.test_b::test_skip[x]": "skip",
    }


def test_parse_junit_missing_file(tmp_path: Path) -> None:
    assert parse_junit(tmp_path / "missing.xml") == {}
