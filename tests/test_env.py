import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from proving_ground import config, env
from proving_ground.config import BLACK, BLACK_AT_MERGE, DOCKER, TARGETS
from proving_ground.runner import grade
from proving_ground.taskpack.model import (
    Baseline,
    Task,
    load_task,
    load_task_baseline,
    save_baseline,
    save_commit_baseline,
    save_task,
    update_task,
)

PYPROJECT = """
[project]
name = "demo"
dependencies = ["click>=8", "tomli; python_version<'3.11'"]
[project.optional-dependencies]
d = ["aiohttp>=3.10"]
jupyter = ["ipython"]
[dependency-groups]
tests = ["pytest>=7", "pytest-xdist"]
cov-tests = [{ include-group = "tests" }, "pytest-cov"]
docs = ["sphinx"]
"""


def task(base_head: str, env_id: str | None = None) -> Task:
    return Task(
        target="t", number=7, title="t", merged_at="", merge_sha="m", base_head=base_head,
        issue_number=1, issue_title="i", issue_body="b", test_files=[], other_files=[], env=env_id,
    )  # fmt: skip


def test_requirements_read_the_commit_pyproject(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clone = tmp_path / "black"
    clone.mkdir()
    (clone / "pyproject.toml").write_text(PYPROJECT)
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@e", "commit", "-qm", "x"]):
        subprocess.run(["git", *args], cwd=clone, check=True)
    monkeypatch.setattr(config, "WORK", tmp_path)  # Target.clone is WORK / <repo name>
    target = replace(BLACK, repo="x/black", env_groups=("cov-tests",))
    assert env.requirements(target, "HEAD") == [
        "click>=8", "tomli; python_version<'3.11'", "aiohttp>=3.10", "pytest>=7", "pytest-xdist", "pytest-cov",
    ]  # fmt: skip


def test_images_are_named_by_environment() -> None:
    assert env.test_image(BLACK, None) == "pg-black-test"
    assert env.agent_image(None) == "pg-agent"
    assert env.test_image(BLACK_AT_MERGE, "abc123") == "pg-black-test:abc123"
    assert env.agent_image("abc123") == "pg-agent:abc123"
    assert env.env_id("x\n") == env.env_id("x\n") != env.env_id("y\n")


def test_packs_share_one_clone() -> None:
    assert BLACK.clone == BLACK_AT_MERGE.clone
    assert BLACK.pack != BLACK_AT_MERGE.pack


def test_task_baseline_is_its_commit_or_the_pack_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "PACKS", tmp_path)
    target = replace(BLACK, name="demo")
    save_commit_baseline(target, Baseline(head="merge1", passing=["a"], seconds=1.0, failing=["z"]))
    assert load_task_baseline(target, task("merge1")).failing == ["z"]
    with pytest.raises(ValueError, match="no baseline"):
        load_task_baseline(target, task("other"))
    save_baseline(target, Baseline(head="main1", passing=["b"], seconds=1.0))
    assert load_task_baseline(target, task("main1")).passing == ["b"]
    with pytest.raises(ValueError, match="no baseline"):
        load_task_baseline(target, task("other"))


def test_grade_refuses_a_baseline_of_another_commit(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not at the baseline"):
        grade(BLACK, task("merge1"), Baseline(head="main1", passing=[], seconds=0), tmp_path, tmp_path)


def test_env_id_ignores_comments_and_order() -> None:
    a = "# uv pip compile --exclude-newer 2026-06-10\naiohttp==3.14.1\npytest==9.0.3\n"
    b = "# uv pip compile --exclude-newer 2026-06-11\npytest==9.0.3\naiohttp==3.14.1\n"
    assert env.env_id(a) == env.env_id(b)
    assert env.env_id(a) != env.env_id(a.replace("9.0.3", "9.1.0"))


def test_task_baseline_must_share_the_task_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "PACKS", tmp_path)
    target = replace(BLACK, name="demo")
    save_commit_baseline(target, Baseline(head="m", passing=[], seconds=1.0, env="old"))
    with pytest.raises(ValueError, match="its baseline in old"):
        load_task_baseline(target, task("m", "new"))
    assert load_task_baseline(target, task("m", "old")).env == "old"


def test_update_task_keeps_changes_made_since_another_copy_was_loaded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "PACKS", tmp_path / "packs")
    monkeypatch.setattr(config, "WORK", tmp_path / "work")
    target = replace(BLACK, name="demo")
    save_task(target, task("m"))
    stale_copy = load_task(target, 7)
    update_task(target, 7, lambda t: t.details.__setitem__("issue_repro", {"verdict": "shows_bug"}))
    update_task(target, 7, lambda t: setattr(t, "spec", {"units": []}))
    stored = load_task(target, 7)
    assert stored.details["issue_repro"] == {"verdict": "shows_bug"}
    assert stored.spec == {"units": []}
    assert "issue_repro" not in stale_copy.details


def test_sqlglot_uses_its_fixed_requirements_and_own_images() -> None:
    sqlglot = TARGETS["sqlglot"]
    assert env.requirements(sqlglot, "any-sha") == list(sqlglot.env_requirements)
    assert env.test_image(sqlglot, "abc") == "pg-sqlglot-test:abc"
    assert (DOCKER / sqlglot.test_docker / "Dockerfile").exists()
    assert sqlglot.clone.name == "sqlglot" and sqlglot.base == "merge" and sqlglot.probe == "sqlglot"


def test_ensure_image_rebuilds_only_a_missing_or_outdated_image(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "Dockerfile").write_text("FROM python:3.12-slim\n")
    lock = tmp_path / "lock.txt"
    lock.write_text("pytest==9.2.0\n")
    current = env.recipe(tmp_path, lock)
    built: list[str] = []
    monkeypatch.setattr(env, "build_image", lambda *args, **kwargs: built.append(args[2]))
    for image, label in (("missing", None), ("legacy", ""), ("current", current), ("outdated", "0123456789abcdef")):
        monkeypatch.setattr(env, "image_recipe", lambda _image, label=label: label)
        env.ensure_image(tmp_path, lock, image)
    assert built == ["missing", "outdated"]
    assert env.recipe(tmp_path, lock, {"AGENT_PYTHONPATH": "/work"}) != current
