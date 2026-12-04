import json
from pathlib import Path

import pytest

from proving_ground.arena import units
from proving_ground.arena.experiment import Arm, Experiment
from proving_ground.taskpack.model import Task
from proving_ground.taskpack.report import carry_reviews, fully_specified, headline, mark_stale, set_review, summary


def make_task(number: int, labels: dict[str, bool] | None, status: str = "valid") -> Task:
    task = Task(
        target="black", number=number, title="t", merged_at="", merge_sha="", base_head="",
        issue_number=1, issue_title="i", issue_body="b", test_files=[], other_files=[], status=status,
    )  # fmt: skip
    if labels is not None:
        units = [
            {"key": k, "tests": [k], "specified": v, "behaviors_not_in_issue": [], "reason": ""}
            for k, v in labels.items()
        ]
        task.spec = {"units": units, "fully_specified": all(labels.values()), "review": None}
    return task


def test_review_override_wins_over_judge() -> None:
    task = make_task(1, {"a": True, "b": False})
    assert fully_specified(task) is False
    set_review(task, "b", True, by="devon", note="the issue implies it")
    assert fully_specified(task) is True
    assert task.spec is not None and task.spec["fully_specified"] is True


def test_review_rejects_unknown_unit_and_unjudged_task() -> None:
    with pytest.raises(ValueError, match="no unit"):
        set_review(make_task(1, {"a": True}), "zzz", True, by="devon", note="")
    with pytest.raises(ValueError, match="not been judged"):
        set_review(make_task(2, None), "a", True, by="devon", note="")


def test_summary_counts() -> None:
    tasks = [make_task(1, {"a": True}), make_task(2, {"a": False}), make_task(3, None), make_task(4, None, "invalid")]
    tasks[3].problems = ["reverse_failed"]
    text = summary(tasks)
    assert "valid tasks: 3" in text
    assert "invalid, by problem: reverse_failed 1" in text
    assert "fully specified with a current issue (headline set): 1" in text
    assert "judged: 2 of 3" in text


def test_a_stale_issue_keeps_a_fully_specified_task_out_of_the_headline() -> None:
    task = make_task(1, {"a": True})
    assert headline(task)
    mark_stale(task, by="devon", note="example no longer fails")
    assert fully_specified(task) and not headline(task)
    text = summary([task])
    assert "(headline set): 0" in text
    assert "of which 1 have a stale issue" in text


def test_reviews_carry_only_to_an_identical_task() -> None:
    source = make_task(1, {"a": True, "b": True})
    set_review(source, "b", False, by="devon", note="pins a message")
    target = make_task(1, {"a": True, "b": True})
    assert carry_reviews(target, source, "black", same_tests=lambda x, y: True) == 1
    assert fully_specified(target) is False
    assert "Carried from the black pack" in target.spec["review"]["overrides"]["b"]["note"]  # type: ignore[index]

    other = make_task(1, {"a": True, "b": True})
    assert carry_reviews(other, source, "black", same_tests=lambda x, y: False) == 0
    other.issue_body = "changed"
    assert carry_reviews(other, source, "black", same_tests=lambda x, y: True) == 0
    assert fully_specified(other) is True


def test_label_snapshot_keeps_the_labels_of_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    task = make_task(7, {"a": True, "b": True})
    exp = Experiment(name="e", target="black", tasks=[7], arms=[Arm("x", "m")], baseline_arm="x", trials=1, seed=1)
    monkeypatch.setattr(units, "labels_path", lambda e: tmp_path / "labels.json")
    with pytest.raises(FileNotFoundError, match="arena-freeze"):
        units.load_labels(exp)
    (tmp_path / "labels.json").write_text(json.dumps(units.snapshot([task])))
    set_review(task, "b", False, by="devon", note="relabeled after the outcomes")
    rows = [{"task": 7, "arm": "x", "outcome": "agent_failure", "fail_to_pass_failed": ["b"]}]
    outcomes = units.unit_outcomes(exp, rows)
    assert [(o["unit"], o["specified"], o["passed"]) for o in outcomes] == [("a", True, True), ("b", True, False)]
    (tmp_path / "labels.json").write_text("{}")
    with pytest.raises(ValueError, match="no labels for tasks"):
        units.load_labels(exp)
