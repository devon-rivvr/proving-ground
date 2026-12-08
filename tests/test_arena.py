import json
import math

import pytest

from proving_ground.arena import batch, compare, recheck, regrade, report, stats
from proving_ground.arena.batch import WindowExhaustedError, wait_for_window, window_share
from proving_ground.arena.experiment import Arm, Experiment, final_rows
from proving_ground.arena.regrade import edited_other_tests
from proving_ground.runner import bash_commands, classify, diff_files, network_flags, summarize_stream
from proving_ground.taskpack import build, rewrite
from proving_ground.taskpack.model import Task


def experiment(**kw) -> Experiment:
    base = {"name": "e", "target": "black", "tasks": [1, 2], "arms": [Arm("a", "m-a"), Arm("b", "m-b")],
            "baseline_arm": "a", "trials": 2, "seed": 7}  # fmt: skip
    return Experiment(**(base | kw))


def test_schedule_covers_every_cell_once_in_a_seeded_order() -> None:
    e = experiment()
    cells = e.schedule()
    assert sorted(cells) == sorted((t, a, i) for t in (1, 2) for a in ("a", "b") for i in (1, 2))
    assert cells == experiment().schedule()
    assert cells != experiment(seed=8).schedule()


def test_final_rows_takes_first_real_attempt_and_excludes_after_retries() -> None:
    e = experiment(infra_retries=1)
    rows = [
        {"task": 1, "arm": "a", "trial": 1, "outcome": "infra_failure"},
        {"task": 1, "arm": "a", "trial": 1, "outcome": "resolved"},
        {"task": 2, "arm": "a", "trial": 1, "outcome": "infra_failure"},
        {"task": 2, "arm": "b", "trial": 1, "outcome": "infra_failure"},
        {"task": 2, "arm": "b", "trial": 1, "outcome": "infra_failure"},
    ]
    settled = final_rows(e, rows)
    assert settled[(1, "a", 1)]["outcome"] == "resolved"
    assert (2, "a", 1) not in settled  # one retry left
    assert settled[(2, "b", 1)]["outcome"] == "excluded"


def test_paired_rates_and_differences() -> None:
    rows = [
        {"task": 1, "arm": "a", "outcome": "resolved"},
        {"task": 1, "arm": "a", "outcome": "agent_failure"},
        {"task": 1, "arm": "b", "outcome": "resolved"},
        {"task": 2, "arm": "a", "outcome": "agent_failure"},
        {"task": 2, "arm": "b", "outcome": "excluded"},
    ]
    rates = stats.per_task_rates(rows, ["a", "b"], [1, 2])
    assert rates == {1: {"a": (1, 2), "b": (1, 1)}, 2: {"a": (0, 1), "b": (0, 0)}}
    assert stats.paired_differences(rates, "a", "b") == [0.5]  # task 2 has no scored b trial
    assert stats.arm_values(rates, "a") == [0.5, 0.0]


def test_bootstrap_ci_brackets_the_mean_and_is_seeded() -> None:
    values = [0.0, 0.5, 1.0, 1.0, 0.0, 0.5]
    lo, hi = stats.bootstrap_ci(values, resamples=2000, alpha=0.05, seed=1)
    assert lo <= sum(values) / len(values) <= hi
    assert (lo, hi) == stats.bootstrap_ci(values, resamples=2000, alpha=0.05, seed=1)
    assert all(math.isnan(x) for x in stats.bootstrap_ci([], resamples=10, alpha=0.05, seed=1))


def test_mde_shrinks_with_more_tasks() -> None:
    assert math.isclose(stats.mde(12, 0.4, alpha=0.05, power=0.8), 2.8016 * 0.4 / 12**0.5, rel_tol=1e-3)
    assert stats.mde(48, 0.4, alpha=0.05, power=0.8) < stats.mde(12, 0.4, alpha=0.05, power=0.8)


def test_window_share_reads_fractions_and_percentages() -> None:
    info = {"unifiedWindows": {"five_hour": {"utilization": 42, "resetsAt": 100}, "seven_day": {"utilization": 0.1}}}
    assert window_share(info, "five_hour") == (0.42, 100)
    assert window_share(info, "seven_day") == (0.1, None)
    assert window_share(None, "five_hour") == (0.0, None)


def test_classify() -> None:
    grade_ok = {"suite_ran": True, "suite_timed_out": False, "resolved": True}
    grade_fail = grade_ok | {"resolved": False}
    ok = {"result_subtype": "success", "is_error": False, "rate_limit": {"status": "allowed"}}
    assert classify(ok, grade_ok) == ("resolved", "all_tests_pass")
    assert classify(ok, grade_fail) == ("agent_failure", "tests_fail")
    assert classify(ok | {"result_subtype": "error_max_turns", "is_error": True}, grade_fail)[1] == "max_turns"
    assert classify(ok | {"rate_limit": {"status": "rejected"}}, None) == ("infra_failure", "rate_limit_rejected")
    assert classify({"result_subtype": None, "exit_code": 1}, None)[0] == "infra_failure"
    assert classify(ok, {"suite_ran": False, "suite_timed_out": False, "resolved": False})[0] == "infra_failure"
    assert classify(ok, {"suite_ran": False, "suite_timed_out": True, "resolved": False})[1] == "suite_timed_out"


def test_network_flags() -> None:
    fetching = [
        "git clone https://github.com/psf/black /tmp/b",
        "pip install black",
        "cd /tmp && pip download black==25.1.0 --no-deps 2>&1 | tail -3",
        "curl -sL https://pypi.org/pypi/black/json",
        "uv pip install -e .",
        "python -c 'import urllib.request; urllib.request.urlopen(\"https://pypi.org\")'",
    ]
    quiet = [
        "pytest -q tests/test_black.py",
        "cat > tests/data/cases/x.py <<'EOF'\n# Regression test for https://github.com/psf/black/issues/3438\nEOF",
        "sed -i 's|https://github.com/psf/black/issues/4033|issue 4033|' src/black/__init__.py",
        "grep -rn 'requests' docs/",
        "git diff --stat",
        'python -c "import aiohttp" 2>&1',
    ]
    assert network_flags(fetching + quiet) == fetching


def test_network_flags_keep_the_match_in_long_commands() -> None:
    command = "python - <<'EOF'\n" + "x = 1\n" * 200 + "EOF\npip download black==23.10.0 --no-deps\n" + "y = 2\n" * 200
    [flag] = network_flags([command])
    assert "pip download black==23.10.0" in flag
    assert flag.startswith("...") and flag.endswith("...")
    assert len(flag) < 400


def test_bootstrap_diff_unpaired() -> None:
    lo, hi = stats.bootstrap_diff_unpaired([0.0, 0.2, 0.1], [0.9, 1.0, 0.8], resamples=2000, alpha=0.05, seed=3)
    assert 0.6 < lo <= hi < 1.0
    assert all(math.isnan(x) for x in stats.bootstrap_diff_unpaired([], [1.0], resamples=10, alpha=0.05, seed=1))


def test_summarize_stream_and_bash_commands() -> None:
    events = [
        {"type": "system", "subtype": "init", "model": "claude-x", "apiKeySource": "none", "claude_code_version": "2"},
        {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]},
        },
        {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file": "a"}}]}},
        {"type": "rate_limit_event", "rate_limit_info": {"status": "allowed"}},
        {"type": "result", "subtype": "success", "is_error": False, "num_turns": 3, "total_cost_usd": 0.1},
    ]
    stream = "\n".join(json.dumps(e) for e in events) + "\nnot json\n"
    summary = summarize_stream(stream)
    assert summary["api_key_source"] == "none"
    assert summary["num_turns"] == 3
    assert summary["tool_calls"] == {"Bash": 1, "Read": 1}
    assert summary["rate_limit"] == {"status": "allowed"}
    assert bash_commands(stream) == ["ls"]


def test_diff_files_and_edited_other_tests() -> None:
    diff = (
        "diff --git a/src/lib.py b/src/lib.py\n--- a/src/lib.py\n+++ b/src/lib.py\n"
        "diff --git a/tests/test_pr.py b/tests/test_pr.py\n"
        "diff --git a/tests/data/new.py b/tests/data/new.py\nnew file mode 100644\n"
        "diff --git a/tests/old.py b/tests/renamed.py\n"
    )
    files = diff_files(diff)
    assert files == ["src/lib.py", "tests/data/new.py", "tests/old.py", "tests/renamed.py", "tests/test_pr.py"]
    other = edited_other_tests(files, ["tests/test_pr.py"], "tests/")
    assert other == ["tests/data/new.py", "tests/old.py", "tests/renamed.py"]


def test_grading_line_reports_old_grading_and_regrade_flips(monkeypatch) -> None:
    e = experiment()
    new = [{"outcome": "resolved", "tests_reset": "all"}, {"outcome": "agent_failure", "tests_reset": "all"}]
    assert "every trial" in report.grading_line(e, new)

    old = [{"outcome": "resolved"}, {"outcome": "agent_failure"}, {"outcome": "excluded"}]
    monkeypatch.setattr(regrade, "load_regrade", lambda _: None)
    assert "2 of 2 trials" in report.grading_line(e, old)
    assert "not yet been checked" in report.grading_line(e, old)

    checked = [
        {"task": 1, "arm": "a", "trial": 1, "outcome": "resolved", "strict_resolved": True},
        {"task": 2, "arm": "b", "trial": 2, "outcome": "resolved", "strict_resolved": False},
    ]
    monkeypatch.setattr(regrade, "load_regrade", lambda _: checked)
    line = report.grading_line(e, old)
    assert "2 of them edited another test" in line
    assert "1 changed outcome: #2 b t2." in line


def test_regrade_apply_scores_the_strict_outcome() -> None:
    settled = {
        (1, "a", 1): {"outcome": "resolved", "pass_to_pass_failed": [], "fail_to_pass_failed": []},
        (2, "a", 1): {"outcome": "agent_failure", "pass_to_pass_failed": ["t"], "fail_to_pass_failed": []},
        (3, "a", 1): {"outcome": "resolved"},
    }
    checked = [
        {"task": 1, "arm": "a", "trial": 1, "strict_resolved": False, "strict_suite_ran": True,
         "strict_fail_to_pass_failed": [], "strict_pass_to_pass_failed": ["p"]},
        {"task": 2, "arm": "a", "trial": 1, "strict_resolved": True, "strict_suite_ran": True,
         "strict_fail_to_pass_failed": [], "strict_pass_to_pass_failed": []},
        {"task": 3, "arm": "a", "trial": 1, "strict_resolved": False, "strict_suite_ran": False,
         "strict_fail_to_pass_failed": None, "strict_pass_to_pass_failed": None},
    ]  # fmt: skip
    out = regrade.apply(settled, checked)
    assert out[(1, "a", 1)]["outcome"] == "agent_failure"
    assert out[(1, "a", 1)]["recorded_outcome"] == "resolved"
    assert out[(1, "a", 1)]["pass_to_pass_failed"] == ["p"]
    assert out[(2, "a", 1)]["outcome"] == "resolved"
    assert out[(3, "a", 1)] == settled[(3, "a", 1)]
    assert settled[(1, "a", 1)]["outcome"] == "resolved"
    assert regrade.apply(settled, None) == settled


def test_compare_verdict_follows_the_interval() -> None:
    assert "fewer" in compare.verdict("x", "b", "a", -0.5, -0.1)
    assert "more" in compare.verdict("x", "b", "a", 0.1, 0.5)
    assert "no difference" in compare.verdict("x", "b", "a", -0.5, 0.1)


def test_arm_effort_is_validated_and_labeled() -> None:
    assert Arm("opus", "claude-opus-5-5", effort="high").effort_label == "high"
    assert Arm("haiku", "claude-haiku-5-5").effort_label == "not set (CLI default: medium)"
    with pytest.raises(ValueError, match="unknown effort"):
        Arm("opus", "claude-opus-5-5", effort="ultra")


def test_interval_label_follows_alpha() -> None:
    assert stats.interval_label(0.05) == "95%"
    assert stats.interval_label(0.025) == "97.5%"
    assert "97.5% interval" in compare.verdict("x", "b", "a", -0.5, 0.1, alpha=0.025)


def test_effort_line_flags_trials_off_their_arm_level() -> None:
    exp = experiment(arms=[Arm("a", "m-a", effort="medium"), Arm("b", "m-b", effort="medium")])
    rows = [
        {"task": 1, "arm": "a", "trial": 1, "effort": "medium", "effort_reported": ["medium"]},
        {"task": 1, "arm": "b", "trial": 1, "effort": "medium", "effort_reported": ["high", "medium"]},
    ]
    line = report.effort_line(exp, rows)
    assert line is not None and "1 of 2" in line and "#1 b t1" in line
    assert report.effort_line(experiment(), rows) is None


def test_window_line_reports_first_last_and_peak() -> None:
    rows = [{"seven_day_share": 0.02, "five_hour_share": 0.1}, {"seven_day_share": 0.05, "five_hour_share": 0.3}]
    assert report.window_line(rows) == (
        "Subscription use: the 7-day window stood at 2% after the first attempt and 5% after the last; "
        "the 5-hour window peaked at 30%."
    )


def test_recheck_selects_trials_that_failed_only_by_breaking_another_test() -> None:
    # trials.jsonl stores counts; regraded rows store test names: both work.
    assert recheck.broke_only_other_tests(
        {"outcome": "agent_failure", "fail_to_pass_failed": 0, "pass_to_pass_failed": 2}
    )
    assert recheck.broke_only_other_tests(
        {"outcome": "agent_failure", "fail_to_pass_failed": [], "pass_to_pass_failed": ["t"]}
    )
    assert not recheck.broke_only_other_tests(
        {"outcome": "agent_failure", "fail_to_pass_failed": 1, "pass_to_pass_failed": 2}
    )
    assert not recheck.broke_only_other_tests(
        {"outcome": "agent_failure", "fail_to_pass_failed": 0, "pass_to_pass_failed": 0}
    )
    assert not recheck.broke_only_other_tests(
        {"outcome": "resolved", "fail_to_pass_failed": 0, "pass_to_pass_failed": 0}
    )
    assert not recheck.broke_only_other_tests(
        {"outcome": "excluded", "fail_to_pass_failed": 0, "pass_to_pass_failed": 1}
    )


def test_recheck_line_appears_only_after_a_recheck(monkeypatch) -> None:
    e = experiment()
    monkeypatch.setattr(recheck, "load_recheck", lambda _: None)
    assert report.recheck_line(e) is None

    rows = [
        {"task": 1, "arm": "a", "trial": 1, "reproduced": True},
        {"task": 2, "arm": "b", "trial": 3, "reproduced": False},
    ]
    monkeypatch.setattr(recheck, "load_recheck", lambda _: rows)
    line = report.recheck_line(e)
    assert line is not None
    assert "1 of 2 failed the same way" in line
    assert "Did not reproduce: #2 b t3." in line
    monkeypatch.setattr(recheck, "load_recheck", lambda _: rows[:1])
    assert report.recheck_line(e).endswith("1 of 1 failed the same way.")


def test_seven_day_limit_stops_until_its_window_resets() -> None:
    e = experiment(seven_day_max=0.4)
    over = {"seven_day_share": 0.41, "five_hour_share": 0.1, "seven_day_resets_at": 1_000}
    with pytest.raises(WindowExhaustedError):
        wait_for_window(e, over, log=print, now=999)
    wait_for_window(e, over, log=print, now=1_001)  # resumed after the reset: carries on
    with pytest.raises(WindowExhaustedError):  # a row recorded without a reset time still stops
        wait_for_window(e, {"seven_day_share": 0.41, "five_hour_share": 0.1}, log=print, now=1_001)
    wait_for_window(e, {"seven_day_share": 0.39, "five_hour_share": 0.1}, log=print, now=0)


def test_each_arm_runs_with_its_own_statement_and_rows_record_it(monkeypatch) -> None:
    original = Task(
        target="sqlglot", number=7, title="t", merged_at="d", merge_sha="m", base_head="m", issue_number=1,
        issue_title="Bug", issue_body="It breaks.", test_files=[], other_files=[],
    )  # fmt: skip
    rewritten = rewrite.rewritten_task(original, "- `x` gives `y`")
    experiment = Experiment(
        name="e-test", target="sqlglot", tasks=[7], baseline_arm="issue", trials=1, seed=1,
        arms=[Arm("issue", "claude-sonnet-5-5"), Arm("rewritten", "claude-sonnet-5-5", statement=rewrite.VERSION)],
    )  # fmt: skip
    seen, rows = {}, []
    monkeypatch.setattr(batch, "load_labels", lambda e: {})
    monkeypatch.setattr(batch, "load_task", lambda target, n: original)
    monkeypatch.setattr(batch, "load_task_baseline", lambda target, t: None)
    monkeypatch.setattr(batch, "ensure_images", lambda target, env: None)
    monkeypatch.setattr(batch, "load_trials", lambda e: [])
    monkeypatch.setattr(batch, "append_trial", lambda e, row: rows.append(row))
    monkeypatch.setattr(rewrite, "load_rewrite", lambda target, t: rewritten)

    def fake_trial(target, task, baseline, model, **kw):
        seen[model, task.issue_body] = True
        return {
            "agent": {"rate_limit": None}, "model": model, "outcome": "resolved", "outcome_reason": "all_tests_pass",
            "network_flags": [], "run_dir": "r",
        }  # fmt: skip

    monkeypatch.setattr(batch, "run_trial", fake_trial)
    batch.run_experiment(experiment, log=lambda *_: None)
    assert {body for _, body in seen} == {"It breaks.", rewritten.issue_body}
    by_arm = {r["arm"]: r for r in rows}
    assert by_arm["issue"]["statement"] == "issue"
    assert by_arm["issue"]["statement_sha"] == rewrite.sha(original.statement)
    assert by_arm["rewritten"]["statement"] == rewrite.VERSION
    assert by_arm["rewritten"]["statement_sha"] == rewrite.sha(rewritten.statement)


def test_an_experiment_refuses_a_task_whose_statement_is_still_pending(monkeypatch) -> None:
    pending = Task(
        target="sqlglot", number=7, title="t", merged_at="d", merge_sha="m", base_head="m", issue_number=1,
        issue_title="(pending)", issue_body="(pending)", test_files=[], other_files=[],
        details={"statement_source": build.PENDING},
    )  # fmt: skip
    experiment = Experiment(
        name="e-test", target="sqlglot", tasks=[7], baseline_arm="a", trials=1, seed=1,
        arms=[Arm("a", "claude-sonnet-5-5")],
    )  # fmt: skip
    monkeypatch.setattr(batch, "load_labels", lambda e: {})
    monkeypatch.setattr(batch, "load_task", lambda target, n: pending)
    with pytest.raises(ValueError, match="no statement yet"):
        batch.run_experiment(experiment, log=lambda *_: None)
