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

A node target needs no lock of its own: the commit's package-lock.json is one. Its
environment is the files `npm ci` reads (package.json, package-lock.json, .npmrc) and the
Node version in .nvmrc, stored in the pack under envs/<id>/, where the id is a hash of
those files. Both images come from docker/node/Dockerfile, whose stages share the layers
that install the dependencies and the test browser.
"""

from __future__ import annotations

import hashlib
import json
import re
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


# What `npm ci` and the image read from a node commit; the first two are required.
NODE_FILES = ("package.json", "package-lock.json", ".npmrc", ".nvmrc")


def node_files(target: Target, sha: str) -> dict[str, str]:
    """The commit's copies of NODE_FILES that exist."""
    files = {}
    for name in NODE_FILES:
        proc = sh("git", "show", f"{sha}:{name}", cwd=target.clone, check=False)
        if proc.returncode == 0:
            files[name] = proc.stdout
    missing = {"package.json", "package-lock.json"} - set(files)
    if missing:
        raise ValueError(f"{sha[:12]} has no {', '.join(sorted(missing))}")
    return files


def node_version(files: dict[str, str]) -> str:
    """The Node version to run: .nvmrc's exact version, else package.json's engines major."""
    nvmrc = files.get(".nvmrc", "").strip().removeprefix("v")
    if nvmrc:
        return nvmrc
    engines = str(json.loads(files["package.json"]).get("engines", {}).get("node", ""))
    major = re.match(r"\D*(\d+)", engines)
    if not major:
        raise ValueError("no .nvmrc and no engines.node to choose a Node version from")
    return major.group(1)


def node_env_id(files: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(f"{name}\0{files[name]}\0".encode())
    return digest.hexdigest()[:12]


def node_env_dir(target: Target, env: str) -> Path:
    return target.pack / "envs" / env


def pin_node(target: Target, sha: str) -> str:
    """Store the commit's node environment files and return the environment's id."""
    files = node_files(target, sha)
    node_version(files)  # refuse an environment no image can be built for
    env = node_env_id(files)
    folder = node_env_dir(target, env)
    if not folder.exists():
        tmp = folder.with_name(folder.name + ".tmp")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        for name, text in files.items():
            (tmp / name).write_text(text)
        tmp.rename(folder)
    return env


def pin(target: Target, sha: str, date: str) -> str:
    """Lock the commit's test environment at `date`, store the lock, and return its id."""
    if target.stack == "node":
        return pin_node(target, sha)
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


def recipe(
    dockerfile_dir: Path, requirements_file: Path | None, build_args: dict[str, str] | None = None,
    *, context: dict[str, Path] | None = None, stage: str | None = None,
) -> str:  # fmt: skip
    """A hash of what an image is built from: its Dockerfile, its lock or other context
    files, its build arguments and the stage it builds."""
    digest = hashlib.sha256((dockerfile_dir / "Dockerfile").read_bytes())
    if requirements_file is not None:
        digest.update(requirements_file.read_bytes())
    for name, path in sorted((context or {}).items()):
        digest.update(f"{name}\0".encode() + path.read_bytes())
    digest.update(repr(sorted((build_args or {}).items())).encode())
    if stage:
        digest.update(f"stage\0{stage}".encode())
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


BUILD_TIMEOUT_SECONDS = 3600  # a node image installs its dependencies and a browser


def build_image(
    dockerfile_dir: Path, requirements_file: Path | None, image: str, build_args: dict[str, str] | None = None,
    *, context: dict[str, Path] | None = None, stage: str | None = None,
) -> None:  # fmt: skip
    """Build from the Dockerfile with a context of the lock as requirements.txt, or of the
    given files under their names."""
    label = f"{RECIPE_LABEL}={recipe(dockerfile_dir, requirements_file, build_args, context=context, stage=stage)}"
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(dockerfile_dir / "Dockerfile", tmp)
        if requirements_file is not None:
            shutil.copy(requirements_file, Path(tmp) / "requirements.txt")
        for name, path in (context or {}).items():
            shutil.copy(path, Path(tmp) / name)
        args = [f"--build-arg={k}={v}" for k, v in (build_args or {}).items()]
        if stage:
            args.append(f"--target={stage}")
        proc = sh(
            "docker", "build", "-q", *args, "--label", label, "-t", image, tmp,
            check=False, timeout=BUILD_TIMEOUT_SECONDS,
        )  # fmt: skip
        if proc.returncode != 0:
            raise RuntimeError(f"building {image} failed:\n{proc.stderr[-3000:]}")


def ensure_image(
    dockerfile_dir: Path, requirements_file: Path | None, image: str, build_args: dict[str, str] | None = None,
    *, context: dict[str, Path] | None = None, stage: str | None = None,
) -> None:  # fmt: skip
    """Build the image unless it exists and was built from the same recipe. An image from
    an older Dockerfile is rebuilt, so a change to how the suite runs reaches every image.

    An image built before the label existed is kept: rebuilding it could pull a newer base
    image under an experiment that is running. `images --rebuild` replaces it on purpose."""
    current = image_recipe(image)
    wanted = recipe(dockerfile_dir, requirements_file, build_args, context=context, stage=stage)
    if current is None or (current and current != wanted):
        build_image(dockerfile_dir, requirements_file, image, build_args, context=context, stage=stage)


NODE_DOCKER = DOCKER / "node"


def ensure_node_images(target: Target, env: str, *, rebuild: bool = False) -> None:
    """Build a node environment's test and agent images, from the stages of one Dockerfile."""
    folder = node_env_dir(target, env)
    if not folder.exists():
        raise ValueError(f"no environment {env!r} in {target.name}'s pack")
    files = {p.name: p.read_text() for p in sorted(folder.iterdir()) if p.is_file()}
    args = {"NODE_VERSION": node_version(files), "TEST_COMMAND": target.test_command}
    with tempfile.TemporaryDirectory() as tmp:
        context = {}
        for name in ("package.json", "package-lock.json", ".npmrc"):  # the Dockerfile copies all three
            context[name] = Path(tmp) / name
            context[name].write_text(files.get(name, ""))
        for script in ("playwright-suite.mjs", "ts-interface.mjs"):
            context[script] = NODE_DOCKER / script
        for stage, image in (("test", test_image(target, env)), ("agent", agent_image(env))):
            if rebuild:
                build_image(NODE_DOCKER, None, image, args, context=context, stage=stage)
            else:
                ensure_image(NODE_DOCKER, None, image, args, context=context, stage=stage)


def ensure_images(target: Target, env: str | None, *, rebuild: bool = False) -> None:
    """Build the environment's test and agent images unless they are current."""
    if target.stack == "node":
        if env is None:
            raise ValueError(f"{target.name} has an environment per commit; give one")
        ensure_node_images(target, env, rebuild=rebuild)
        return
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
