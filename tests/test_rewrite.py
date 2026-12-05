import json

import pytest

from proving_ground.arena.experiment import Arm
from proving_ground.config import TARGETS
from proving_ground.taskpack import rewrite, spec
from proving_ground.taskpack.model import Task


def task(**kw) -> Task:
    base = dict(
        target="sqlglot",
        number=1,
        title="t",
        merged_at="2026-11-01",
        merge_sha="m",
        base_head="m",
        issue_number=2,
        issue_title="Bug in GROUP BY ()",
        issue_body="It breaks.",
        test_files=["tests/test_x.py"],
        other_files=["sqlglot/generator.py", "sqlglot/dialects/sqlite.py"],
    )
    return Task(**(base | kw))


DIFF = """diff --git a/sqlglot/generator.py b/sqlglot/generator.py
@@ -10,6 +10,9 @@ class Generator(metaclass=_Generator):
     def group_sql(self, expression):
+        if self._is_global_aggregate(expression):
+            return ""
+    def _is_global_aggregate(self, expression):
 unchanged context line with def other_function(x):
"""


def test_rewritten_issue_keeps_the_original_text_and_appends_the_addition():
    t = rewrite.rewritten_task(task(), "  - `SELECT 1 FROM t GROUP BY ()` raises an error.\n")
    assert t.statement == (
        "Bug in GROUP BY ()\n\nIt breaks.\n\n**More detail on the expected behavior**\n\n"
        "- `SELECT 1 FROM t GROUP BY ()` raises an error.\n"
    )
    assert task().statement == "Bug in GROUP BY ()\n\nIt breaks."


def test_fix_names_takes_files_and_the_functions_and_classes_the_diff_touches():
    names = rewrite.fix_names(task(), DIFF)
    assert {"sqlglot/generator.py", "generator.py", "sqlite.py", "Generator", "_is_global_aggregate"} <= names
    assert "group_sql" not in names  # an unchanged context line inside the hunk
    assert "other_function" not in names


def test_mechanical_flags_only_names_the_agent_could_not_have_had():
    names = {"generator.py", "Generator", "_is_global_aggregate", "SQLite", "sql"}
    addition = "Fix `_is_global_aggregate` in generator.py. In SQLite, `SELECT 1` keeps its Generator output. sql"
    allowed = "class TestSQLite: ... the issue mentions the generator"
    # SQLite is allowed by TestSQLite (any case, any position); "Generator" by "generator";
    # "sql" is too short to flag.
    assert rewrite.mechanical_flags(names, addition, allowed) == ["_is_global_aggregate", "generator.py"]


def test_mechanical_flags_need_a_whole_word_in_the_addition():
    assert rewrite.mechanical_flags({"group_sql"}, "see my_group_sql_helper", "") == []
    assert rewrite.mechanical_flags({"group_sql"}, "call group_sql()", "") == ["group_sql"]


def test_arm_statement_must_be_known():
    assert Arm("a", "m").statement == "issue"
    assert Arm("a", "m", statement=rewrite.VERSION).statement == rewrite.VERSION
    with pytest.raises(ValueError, match="unknown statement"):
        Arm("a", "m", statement="rewrite-v0")


def test_load_rewrite_refuses_a_failed_rewrite_and_a_changed_issue(tmp_path, monkeypatch):
    t = task()
    monkeypatch.setattr(rewrite, "path", lambda target, number: tmp_path / f"{number}.json")
    good = {
        "passed": True,
        "original_statement_sha": rewrite.sha(t.statement),
        "issue_body": rewrite.rewritten_body(t, "- more"),
    }
    (tmp_path / "1.json").write_text(json.dumps(good))
    assert rewrite.load_rewrite(TARGETS["sqlglot"], t).issue_body.endswith("- more\n")

    (tmp_path / "1.json").write_text(json.dumps(good | {"passed": False}))
    with pytest.raises(ValueError, match="failed its checks"):
        rewrite.load_rewrite(TARGETS["sqlglot"], t)

    (tmp_path / "1.json").write_text(json.dumps(good))
    with pytest.raises(ValueError, match="issue changed"):
        rewrite.load_rewrite(TARGETS["sqlglot"], task(issue_body="Edited."))


def test_stored_key_matches_an_older_shorter_key_by_its_tests():
    t = task(spec={"units": [{"key": "tests/test_black.py::test_x", "tests": ["tests/test_black.py::test_x"]}]})
    unit = spec.Unit(
        key="tests/test_black.py::test_x + tests/data/x.toml", source="", tests=["tests/test_black.py::test_x"]
    )
    assert rewrite.stored_key(t, unit) == "tests/test_black.py::test_x"
    other = spec.Unit(key="tests/test_black.py::test_y", source="", tests=["tests/test_black.py::test_y"])
    with pytest.raises(ValueError, match="no stored label"):
        rewrite.stored_key(t, other)
