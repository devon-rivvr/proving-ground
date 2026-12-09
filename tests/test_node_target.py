"""A private node target: local target files, node environments, file statements and prompts."""

import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from proving_ground import env, runner, suite
from proving_ground.arena.experiment import load_experiment
from proving_ground.config import BLACK, EXPERIMENTS, PACKS, WORK, Target, all_targets, local_targets
from proving_ground.runner import AGENT_PROMPT, agent_prompt
from proving_ground.suite import SuiteResult, parse_junit
from proving_ground.taskpack import build, evidence
from proving_ground.taskpack.model import Baseline, Task
from proving_ground.taskpack.testids import spec_file_linked

LOCAL = """
[targets.app]
repo = "org/app"
test_image = "pg-app-test"
changelog = ""
source_prefix = "src/"
tests_prefix = "tests/"
env_excluded = ["tests/flaky.spec.ts::x"]
base = "merge"
stack = "node"
test_command = "npx run-tests"
statements = "file"
statement_kind = "ticket"
root = "{root}"
"""


def node_target(root: Path) -> Target:
    return Target(
        name="app", repo="org/app", test_image="pg-app-test", changelog="", source_prefix="src/",
        tests_prefix="tests/", env_excluded=frozenset(), base="merge", stack="node",
        test_command="npx run-tests", statements="file", statement_kind="ticket", root=root,
    )  # fmt: skip


def test_a_local_target_keeps_its_pack_work_and_experiments_under_its_root(tmp_path: Path) -> None:
    path = tmp_path / "targets.toml"
    path.write_text(LOCAL.format(root=tmp_path / "private"))
    target = local_targets(path)["app"]
    assert target.stack == "node"
    assert target.env_excluded == frozenset({"tests/flaky.spec.ts::x"})
    assert target.pack == tmp_path / "private" / "pack"
    assert target.work == tmp_path / "private" / "work"
    assert target.experiments == tmp_path / "private" / "experiments"
    assert target.clone == tmp_path / "private" / "work" / "app"
    assert target.workspace(3).is_relative_to(tmp_path / "private")
    # A public target keeps everything in this repository.
    assert (BLACK.pack, BLACK.work, BLACK.experiments) == (PACKS / "black", WORK, EXPERIMENTS)


def test_local_targets_refuse_unknown_settings_public_names_and_a_node_target_without_tests(tmp_path: Path) -> None:
    path = tmp_path / "targets.toml"
    path.write_text(LOCAL.format(root=tmp_path) + 'colour = "red"\n')
    with pytest.raises(ValueError, match="unknown settings"):
        local_targets(path)
    path.write_text(LOCAL.format(root=tmp_path).replace("[targets.app]", "[targets.black]"))
    with pytest.raises(ValueError, match="public names"):
        all_targets(path)
    with pytest.raises(ValueError, match="test_command"):
        replace(node_target(tmp_path), test_command="")
    assert local_targets(tmp_path / "missing.toml") == {}


def test_the_node_version_comes_from_nvmrc_or_the_engines_major() -> None:
    assert env.node_version({".nvmrc": "v24.22.2\n", "package.json": "{}"}) == "24.22.2"
    assert env.node_version({"package.json": json.dumps({"engines": {"node": "24.x"}})}) == "24"
    assert env.node_version({"package.json": json.dumps({"engines": {"node": ">=22"}})}) == "22"
    with pytest.raises(ValueError, match="Node version"):
        env.node_version({"package.json": "{}"})


def git_repo(path: Path, files: dict[str, str]) -> str:
    path.mkdir(parents=True)
    for name, text in files.items():
        (path / name).write_text(text)
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@e", "commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=path, check=True)
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=path, capture_output=True, text=True, check=True
    ).stdout.strip()


def test_a_node_environment_is_the_commits_install_files_named_by_their_hash(tmp_path: Path) -> None:
    target = node_target(tmp_path)
    files = {"package.json": '{"name": "app"}', "package-lock.json": "{}", ".nvmrc": "24.22.2\n", "README.md": "x"}
    sha = git_repo(target.clone, files)
    env_id = env.pin(target, sha, "2026-11-16T00:00:00Z")
    stored = env.node_env_dir(target, env_id)
    assert sorted(p.name for p in stored.iterdir()) == [".nvmrc", "package-lock.json", "package.json"]
    assert env_id == env.node_env_id({k: v for k, v in files.items() if k != "README.md"})
    assert env.pin(target, sha, "2026-12-01T00:00:00Z") == env_id  # the date plays no part
    assert env.node_env_id({"a": "1", "b": "2"}) == env.node_env_id({"b": "2", "a": "1"})
    assert env.node_env_id({"a": "1"}) != env.node_env_id({"a": "2"})


def test_a_node_commit_without_a_lockfile_has_no_environment(tmp_path: Path) -> None:
    target = node_target(tmp_path)
    sha = git_repo(target.clone, {"package.json": "{}"})
    with pytest.raises(ValueError, match=r"package-lock\.json"):
        env.pin(target, sha, "")


def test_a_file_statement_gives_the_ticket_key_and_number(tmp_path: Path) -> None:
    target = node_target(tmp_path)
    path = build.statement_path(target, 12)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"id": "ABC-345", "title": "Fix it", "body": "Steps.", "created_at": "2026-11-01"}))
    assert build.file_statement(target, 12) == {
        "number": 345, "title": "Fix it", "body": "Steps.", "createdAt": "2026-11-01", "key": "ABC-345", "source": "",
    }  # fmt: skip
    with pytest.raises(ValueError, match="no statement file"):
        build.file_statement(target, 13)


def test_pathspecs_leave_out_the_changelog_only_when_there_is_one(tmp_path: Path) -> None:
    assert build.without_changelog(BLACK) == [".", ":!CHANGES.md"]
    assert build.without_changelog(node_target(tmp_path)) == ["."]


def test_a_node_test_belongs_to_the_task_when_its_spec_file_is_one_the_pull_request_changed() -> None:
    files = ["tests/unit/cart.spec.ts", "tests/helpers/stub.ts"]
    assert spec_file_linked("unit/cart.spec.ts::totals the items", files, "tests/")
    assert spec_file_linked("tests/unit/cart.spec.ts::totals the items", files, "tests/")
    assert not spec_file_linked("unit/other.spec.ts::totals the items", files, "tests/")
    assert not spec_file_linked("helpers/stub.ts::x", ["tests/unit/cart.spec.ts"], "tests/")


def test_the_python_prompt_is_unchanged_and_a_node_target_gets_its_own(tmp_path: Path) -> None:
    assert agent_prompt(BLACK, "S") == AGENT_PROMPT.format(repo="psf/black", statement="S", changelog="CHANGES.md")
    node = agent_prompt(node_target(tmp_path), "Fix the export.")
    assert "Resolve this ticket by changing the code in /work" in node
    assert "<ticket>\nFix the export.\n</ticket>" in node
    assert "Python" not in node and "changelog" not in node.lower()


def test_an_experiment_lives_under_its_targets_experiments_folder(tmp_path: Path) -> None:
    folder = tmp_path / "e1"
    folder.mkdir()
    design = {
        "name": "e1", "target": "app", "tasks": [1], "baseline_arm": "a", "trials": 1, "seed": 1,
        "arms": [{"name": "a", "model": "m"}],
    }  # fmt: skip
    (folder / "experiment.json").write_text(json.dumps(design))
    experiment = load_experiment("e1", tmp_path)
    assert experiment.folder == folder


def graded_task() -> Task:
    return Task(
        target="app", number=7, title="t", merged_at="", merge_sha="m1", base_head="m1", issue_number=1,
        issue_title="i", issue_body="b", test_files=["tests/unit/a.spec.ts"], other_files=["src/a.ts"],
        fail_to_pass=["unit/a.spec.ts::adds", "unit/a.spec.ts::rounds"], env="e1",
    )  # fmt: skip


def fake_suite(monkeypatch: pytest.MonkeyPatch, runs: list[dict[str, str]]) -> list[list[str] | None]:
    """Replace the suite with one that returns `runs` in order and records what it was asked to run."""
    asked: list[list[str] | None] = []

    def run(
        image: str, tree: Path, out: Path, *, timeout: float, only: list[str] | None = None, tests_prefix: str
    ) -> SuiteResult:
        assert not (tree / "node_modules").exists() and not (tree / ".git").exists()
        asked.append(only)
        return SuiteResult(runs[len(asked) - 1], 1.0)

    monkeypatch.setattr(runner, "run_suite", run)
    monkeypatch.setattr(runner, "reset_tests", lambda *args: None)
    return asked


def workspace(tmp_path: Path) -> Path:
    path = tmp_path / "workspace"
    (path / ".git").mkdir(parents=True)
    (path / "src").mkdir()
    (path / "src" / "a.ts").write_text("export const a = 1\n")
    (path / "node_modules").symlink_to("/opt/deps/node_modules")  # dangling on the host, as in a trial
    return path


BASELINE = Baseline(
    head="m1", passing=["unit/a.spec.ts::adds", "unit/a.spec.ts::rounds", "unit/b.spec.ts::x"], seconds=1
)


def test_a_node_trial_that_fails_a_fail_to_pass_test_is_graded_without_the_whole_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = fake_suite(monkeypatch, [{"unit/a.spec.ts::adds": "pass", "unit/a.spec.ts::rounds": "fail"}])
    result = runner.grade(node_target(tmp_path), graded_task(), BASELINE, workspace(tmp_path), tmp_path / "run")
    assert asked == [["tests/unit/a.spec.ts"]]
    assert result["suite_stage"] == "fail_to_pass_only"
    assert result["fail_to_pass_failed"] == ["unit/a.spec.ts::rounds"]
    assert not result["resolved"]
    assert runner.classify({"result_subtype": "success"}, result) == ("agent_failure", "tests_fail")


def test_a_node_trial_that_passes_its_fail_to_pass_tests_is_decided_by_the_whole_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    passing = {"unit/a.spec.ts::adds": "pass", "unit/a.spec.ts::rounds": "pass"}
    asked = fake_suite(monkeypatch, [passing, passing | {"unit/b.spec.ts::x": "fail"}])
    result = runner.grade(node_target(tmp_path), graded_task(), BASELINE, workspace(tmp_path), tmp_path / "run")
    assert asked == [["tests/unit/a.spec.ts"], None]
    assert result["suite_stage"] == "full"
    assert result["pass_to_pass_failed"] == ["unit/b.spec.ts::x"]
    assert not result["resolved"]

    asked = fake_suite(monkeypatch, [passing, passing | {"unit/b.spec.ts::x": "pass"}])
    result = runner.grade(node_target(tmp_path), graded_task(), BASELINE, workspace(tmp_path / "2"), tmp_path / "run2")
    assert result["resolved"]


def test_a_python_trial_is_graded_by_one_run_of_the_whole_suite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = replace(graded_task(), fail_to_pass=["tests.test_a::test_x"])
    asked = fake_suite(monkeypatch, [{"tests.test_a::test_x": "fail"}])
    result = runner.grade(BLACK, task, Baseline(head="m1", passing=[], seconds=1), workspace(tmp_path), tmp_path / "r")
    assert asked == [None]
    assert result["suite_stage"] == "full"


def test_a_test_whose_worker_was_killed_is_a_crash_and_the_run_says_nothing(tmp_path: Path) -> None:
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuites><testsuite name="unit/a.spec.ts">'
        '<testcase classname="unit/a.spec.ts" name="adds"/>'
        '<testcase classname="unit/a.spec.ts" name="rounds"><failure message="expect(received).toBe(2)"/></testcase>'
        '<testcase classname="unit/b.spec.ts" name="x"><error message="worker process exited unexpectedly'
        ' (code=null, signal=SIGKILL)"/></testcase>'
        "</testsuite></testsuites>"
    )
    outcomes = parse_junit(junit)
    assert outcomes == {
        "unit/a.spec.ts::adds": "pass",
        "unit/a.spec.ts::rounds": "fail",
        "unit/b.spec.ts::x": "crash",
    }
    assert not SuiteResult(outcomes, 1.0).ran
    assert SuiteResult({"unit/a.spec.ts::rounds": "fail"}, 1.0).ran


def fake_runs(monkeypatch: pytest.MonkeyPatch, runs: list[SuiteResult]) -> list[dict]:
    """Replace one run of the suite with `runs` in order, recording how each was asked for."""
    asked: list[dict] = []

    def run_once(image: str, tree: Path, out: Path, **kwargs: object) -> SuiteResult:
        asked.append({"out": out.name, **kwargs})
        return runs[len(asked) - 1]

    monkeypatch.setattr(suite, "run_once", run_once)
    return asked


CRASHED = {
    "logic/a.spec.ts::adds": "pass",
    "logic/heavy.spec.ts::one": "crash",
    "logic/heavy.spec.ts::two": "pass",
    "logic/b.spec.ts::x": "fail",
}


def test_the_spec_files_of_a_killed_worker_run_again_alone_and_decide_their_tests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alone = {"logic/heavy.spec.ts::one": "pass", "logic/heavy.spec.ts::two": "pass"}
    asked = fake_runs(monkeypatch, [SuiteResult(CRASHED, 500.0), SuiteResult(alone, 40.0)])
    result = suite.run_suite("img", tmp_path, tmp_path / "out", tests_prefix="tests/")
    assert asked[1]["out"] == suite.CRASH_RETRY
    assert asked[1]["options"] == ["--workers=1"] and asked[1]["only"] == ["tests/logic/heavy.spec.ts"]
    assert result.outcomes == CRASHED | alone
    assert result.ran and result.isolated == ["tests/logic/heavy.spec.ts"] and result.seconds == 540.0


def test_a_spec_file_whose_worker_is_killed_even_alone_leaves_the_run_not_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    alone = {"logic/heavy.spec.ts::one": "crash", "logic/heavy.spec.ts::two": "pass"}
    fake_runs(monkeypatch, [SuiteResult(CRASHED, 500.0), SuiteResult(alone, 40.0)])
    assert not suite.run_suite("img", tmp_path, tmp_path / "out", tests_prefix="tests/").ran
    fake_runs(monkeypatch, [SuiteResult(CRASHED, 500.0), SuiteResult({}, 900.0, timed_out=True)])
    assert not suite.run_suite("img", tmp_path, tmp_path / "out", tests_prefix="tests/").ran


def test_a_run_without_a_tests_folder_or_without_a_crash_runs_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked = fake_runs(monkeypatch, [SuiteResult(CRASHED, 500.0)])
    assert not suite.run_suite("img", tmp_path, tmp_path / "out").ran
    passing = {"logic/a.spec.ts::adds": "pass"}
    asked = fake_runs(monkeypatch, [SuiteResult(passing, 500.0)])
    assert suite.run_suite("img", tmp_path, tmp_path / "out", tests_prefix="tests/").outcomes == passing
    assert len(asked) == 1


def test_a_bare_npx_runs_an_installed_tool_and_is_not_a_fetch() -> None:
    assert runner.network_flags(["npx tsc --noEmit", "CI=1 npx playwright test --project=unit x"]) == []
    fetches = [
        "npx --yes cowsay hi", "npx -p typescript tsc", "pnpm dlx x", "yarn dlx x", "bunx x", "npm i lodash",
        "npm ci", "npm exec --package=x y", "curl https://example.com",
    ]  # fmt: skip
    for command in fetches:
        assert runner.network_flags([command]), command


def test_a_run_in_which_every_test_file_failed_to_load_ran_and_passed_nothing() -> None:
    nothing_loaded = SuiteResult({}, 1.0, unloadable={"/repo/tests/unit/cart.spec.ts": "Error: Cannot find module"})
    assert nothing_loaded.ran
    assert not SuiteResult({}, 1.0).ran  # no results and nothing unloadable: the suite did not run


def test_refreshing_a_statement_replaces_the_text_and_voids_the_labels_only_when_the_text_changed(
    tmp_path: Path,
) -> None:
    target = node_target(tmp_path)
    path = build.statement_path(target, 12)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"id": "ABC-345", "title": "(pending)", "body": "(pending)", "source": build.PENDING}))
    task = replace(graded_task(), number=12, issue_title="(pending)", issue_body="(pending)", spec={"units": {}})
    task.details["statement_source"] = build.PENDING
    assert build.refresh_statement(target, task)  # the ticket number changes, the text does not
    assert task.issue_number == 345 and task.spec == {"units": {}}
    path.write_text(json.dumps({"id": "ABC-345", "title": "Fix it", "body": "Steps.", "source": "api"}))
    assert build.refresh_statement(target, task)
    assert (task.issue_title, task.issue_body, task.issue_number) == ("Fix it", "Steps.", 345)
    assert task.details["statement_source"] == "api" and task.spec is None
    task.spec = {"units": {}}
    assert not build.refresh_statement(target, task)
    assert task.spec == {"units": {}}


def junit_of(cases: str) -> str:
    return f'<testsuites><testsuite name="s">{cases}</testsuite></testsuites>'


def test_the_failure_evidence_of_a_spec_file_run_again_comes_from_that_run(tmp_path: Path) -> None:
    target = node_target(tmp_path)
    task = replace(graded_task(), fail_to_pass=["unit/a.spec.ts::adds", "unit/c.spec.ts::y"])
    noop = target.work / "out" / target.name / "pr-7" / "noop"
    (noop / suite.CRASH_RETRY).mkdir(parents=True)
    (noop / "junit.xml").write_text(junit_of(
        '<testcase classname="unit/a.spec.ts" name="adds">'
        '<failure message="worker process exited unexpectedly (code=null, signal=SIGKILL)"/></testcase>'
        '<testcase classname="unit/c.spec.ts" name="y"><failure message="expected 3"/></testcase>'
    ))  # fmt: skip
    (noop / suite.CRASH_RETRY / "junit.xml").write_text(junit_of(
        '<testcase classname="unit/a.spec.ts" name="adds"><failure message="expected 2"/></testcase>'
    ))  # fmt: skip
    failures = evidence.node_failures_at_base(target, task)
    assert failures == {"unit/a.spec.ts::adds": "expected 2", "unit/c.spec.ts::y": "expected 3"}
