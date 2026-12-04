"""Test environments, pinned to the date a commit was merged, and their Docker images.

A task built at an old merge commit needs the dependencies its tests ran with then:
black's suite from before October 2026 crashes under pytest 9.2, for one. The repository
does not pin its test dependencies (black's CI installs the latest), so the environment
is what PyPI offered at the merge: the runtime dependencies, extras and dependency groups
that the commit's pyproject.toml declares, locked with `uv pip compile --exclude-newer`.

A lock is stored in the pack under envs/<id>.txt. The id is a hash of the locked versions
only, not of the date that chose them, so tasks whose locks resolve to the same versions
share one environment, and an image can be rebuilt exactly. Each
environment has a test image (<test_image>:<id>) and an agent image (pg-agent:<id>), built
from the Dockerfiles in docker/ with the lock as their requirements.txt.
"""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from proving_ground.config import AGENT_IMAGE, DOCKER, Target
from proving_ground.shell import sh

PYTHON_VERSION = "3.12"  # the images' Python (python:3.12-slim)


def requirements(target: Target, sha: str) -> list[str]:
    """The test environment the commit's pyproject.toml declares, or the target's fixed list."""
    if target.env_requirements:
        return list(target.env_requirements)
    project = tomllib.loads(sh("git", "show", f"{sha}:pyproject.toml", cwd=target.clone).stdout)
    groups: dict[str, list[Any]] = project.get("dependency-groups", {})

    def group(name: str) -> list[str]:
        out: list[str] = []
        for item in groups[name]:
            out += group(item["include-group"]) if isinstance(item, dict) else [item]
        return out

    extras = project["project"].get("optional-dependencies", {})
    reqs = list(project["project"]["dependencies"])
    for name in target.env_extras:
        reqs += extras[name]
    for name in target.env_groups:
        reqs += group(name)
    return reqs


def lock(reqs: list[str], date: str) -> str:
    """Exact versions for every requirement, as PyPI offered them at `date` (RFC 3339)."""
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "requirements.in"
        source.write_text("\n".join(reqs) + "\n")
        out = sh(
            "uv", "pip", "compile", source, "--exclude-newer", date, "--python-version", PYTHON_VERSION,
            "--universal", "--no-header", "--no-annotate", "--quiet",
        ).stdout  # fmt: skip
    return out


def env_id(lock_text: str) -> str:
    """A hash of the requirement lines, so comments and order do not matter."""
    lines = sorted(line.strip() for line in lock_text.splitlines() if line.strip() and not line.startswith("#"))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:12]


def lock_path(target: Target, env: str) -> Path:
    return target.pack / "envs" / f"{env}.txt"


def pin(target: Target, sha: str, date: str) -> str:
    """Lock the commit's test environment at `date`, store the lock, and return its id."""
    text = lock(requirements(target, sha), date)
    env = env_id(text)
    path = lock_path(target, env)
    if not path.exists():  # the first date that produced this lock names it
        path.parent.mkdir(parents=True, exist_ok=True)
        header = f"# uv pip compile --exclude-newer {date} --python-version {PYTHON_VERSION} --universal\n"
        path.write_text(header + text)
    return env


def test_image(target: Target, env: str | None) -> str:
    return target.test_image if env is None else f"{target.test_image}:{env}"


def agent_image(env: str | None) -> str:
    return AGENT_IMAGE if env is None else f"{AGENT_IMAGE}:{env}"


RECIPE_LABEL = "proving-ground.recipe"


def image_exists(image: str) -> bool:
    return sh("docker", "image", "inspect", image, check=False).returncode == 0


def recipe(dockerfile_dir: Path, requirements_file: Path, build_args: dict[str, str] | None = None) -> str:
    """A hash of what an image is built from: its Dockerfile, its lock and its build arguments."""
    digest = hashlib.sha256((dockerfile_dir / "Dockerfile").read_bytes())
    digest.update(requirements_file.read_bytes())
    digest.update(repr(sorted((build_args or {}).items())).encode())
    return digest.hexdigest()[:16]


def image_recipe(image: str) -> str | None:
    """The recipe an image was built from: None if the image is missing, "" if it was built
    before images carried the label."""
    template = f'{{{{ with .Config.Labels }}}}{{{{ index . "{RECIPE_LABEL}" }}}}{{{{ end }}}}'
    proc = sh("docker", "image", "inspect", "--format", template, image, check=False)
    if proc.returncode != 0:
        return None
    label = proc.stdout.strip()
    return "" if label == "<no value>" else label


def build_image(
    dockerfile_dir: Path, requirements_file: Path, image: str, build_args: dict[str, str] | None = None
) -> None:
    label = f"{RECIPE_LABEL}={recipe(dockerfile_dir, requirements_file, build_args)}"
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(dockerfile_dir / "Dockerfile", tmp)
        shutil.copy(requirements_file, Path(tmp) / "requirements.txt")
        args = [f"--build-arg={k}={v}" for k, v in (build_args or {}).items()]
        proc = sh("docker", "build", "-q", *args, "--label", label, "-t", image, tmp, check=False)
        if proc.returncode != 0:
            raise RuntimeError(f"building {image} failed:\n{proc.stderr[-3000:]}")


def ensure_image(
    dockerfile_dir: Path, requirements_file: Path, image: str, build_args: dict[str, str] | None = None
) -> None:
    """Build the image unless it exists and was built from the same recipe. An image from
    an older Dockerfile is rebuilt, so a change to how the suite runs reaches every image.

    An image built before the label existed is kept: rebuilding it could pull a newer base
    image under an experiment that is running. `images --rebuild` replaces it on purpose."""
    current = image_recipe(image)
    if current is None or (current and current != recipe(dockerfile_dir, requirements_file, build_args)):
        build_image(dockerfile_dir, requirements_file, image, build_args)


def ensure_images(target: Target, env: str | None, *, rebuild: bool = False) -> None:
    """Build the environment's test and agent images unless they are current."""
    requirements_file = target.requirements if env is None else lock_path(target, env)
    if requirements_file is None or not requirements_file.exists():
        raise ValueError(f"no requirements for environment {env!r} of {target.name}")
    build_args = {"AGENT_PYTHONPATH": target.agent_pythonpath}
    if rebuild:
        build_image(DOCKER / target.test_docker, requirements_file, test_image(target, env))
        build_image(DOCKER / "agent", requirements_file, agent_image(env), build_args)
        return
    ensure_image(DOCKER / target.test_docker, requirements_file, test_image(target, env))
    ensure_image(DOCKER / "agent", requirements_file, agent_image(env), build_args)
