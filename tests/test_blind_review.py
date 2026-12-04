import json
from pathlib import Path

import pytest

from proving_ground.taskpack.blind_review import AGREED, agreement, check_complete, decide, load_labels, split


def test_split_balances_units_and_keeps_tasks_whole() -> None:
    a, b = split({"1": 5, "2": 3, "3": 2, "4": 2, "5": 1})
    assert sorted(a + b, key=int) == ["1", "2", "3", "4", "5"]
    sizes = {"1": 5, "2": 3, "3": 2, "4": 2, "5": 1}
    assert abs(sum(sizes[k] for k in a) - sum(sizes[k] for k in b)) <= 1


JUDGED = {
    "1": {"u1": {"specified": True}, "u2": {"specified": True}},
    "2": {"v1": {"specified": False}},
    "3": {"w1": {"specified": True}},
}


def test_decide_takes_the_reviewer_when_agreeing_and_the_settler_otherwise() -> None:
    reviewed = {
        "1": {"u1": {"specified": True}, "u2": {"specified": False}},
        "2": {"v1": {"specified": True}},
        "3": {"w1": {"specified": True}},
    }
    settled = {
        "1": {"u2": {"specified": True, "note": "the issue gives it"}},
        "2": {"v1": {"specified": True, "note": "x"}},
    }
    decisions = decide({"1": ["u1", "u2"], "2": ["v1"], "3": ["w1"]}, JUDGED, reviewed, settled)
    assert decisions["1"]["u1"] == (True, AGREED)
    assert decisions["1"]["u2"] == (True, "Settled for the judge: the issue gives it")
    assert decisions["2"]["v1"] == (True, "Settled for the blind reviewer: x")


def test_agreement_counts_units_kappa_and_task_verdicts() -> None:
    decisions = {"1": {"u1": (True, ""), "u2": (False, "")}, "2": {"v1": (True, "")}, "3": {"w1": (True, "")}}
    result = agreement(JUDGED, decisions)
    assert result["units"] == 4 and result["agreeing"] == 2
    assert result["unfair_let_in"] == [1] and result["fair_kept_out"] == [2]
    assert result["tasks_agreeing"] == 1
    # An earlier decision on a unit this review did not see counts too.
    partial = agreement(JUDGED, {"3": {"w1": (True, "")}}, earlier={"3": {}})
    assert partial["unfair_let_in"] == [] and partial["kappa"] == 1.0


def test_labels_must_cover_exactly_the_assignment(tmp_path: Path) -> None:
    (tmp_path / "labels-A.json").write_text(json.dumps({"1": {"u1": {"specified": True}}}))
    (tmp_path / "labels-B.json").write_text(json.dumps({"1": {"u2": {"specified": False}}}))
    labels = load_labels(tmp_path, "labels", ("A", "B"))
    check_complete({"1": ["u1", "u2"]}, labels, "blind labels")
    with pytest.raises(ValueError, match="missing"):
        check_complete({"1": ["u1", "u2", "u3"]}, labels, "blind labels")
