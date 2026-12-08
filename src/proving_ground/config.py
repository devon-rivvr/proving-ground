"""Paths, images and per-repository settings.

The public targets are defined here. A private target (a repository whose code, tasks and
results must stay off this repository) is defined in a local TOML file instead, by default
~/.config/proving-ground/targets.toml, with a `root` folder that holds its pack, its work
folder and its experiments, all outside this repository.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work"  # regenerable: clones, workspaces, run output
PACKS = ROOT / "taskpacks"  # committed: task definitions and baselines
EXPERIMENTS = ROOT / "experiments"
CONFIG_DIR = Path.home() / ".config" / "proving-ground"
TOKEN_FILE = CONFIG_DIR / "oauth-token"
LOCAL_TARGETS = Path(os.environ.get("PROVING_GROUND_TARGETS", CONFIG_DIR / "targets.toml"))
AGENT_IMAGE = "pg-agent"
DOCKER = ROOT / "docker"
# Network mode "api_only": agent containers sit on an internal Docker network whose only
# way out is an allowlist proxy that admits the model API (docker/egress-proxy).
EGRESS_PROXY_IMAGE = "pg-egress-proxy"
EGRESS_PROXY_NAME = "pg-egress-proxy"
INTERNAL_NETWORK = "pg-internal"
NETWORK_MODES = ("open", "api_only")


@dataclass(frozen=True)
class Target:
    """A repository that tasks are mined from."""

    name: str
    repo: str
    test_image: str
    changelog: str
    source_prefix: str
    tests_prefix: str
    # Tests that fail on main for environment reasons, never because of a change.
    env_excluded: frozenset[str]
    # Where each task starts. "main": every task is the pull request reversed on one main
    # commit, in one environment. "merge": each task is the pull request reversed on its
    # own merge commit, with its own baseline, in an environment pinned to its merge date.
    base: str = "main"
    # The test environment: the extras and dependency groups of the repository's
    # pyproject.toml that its tests need, on top of its runtime dependencies.
    env_extras: tuple[str, ...] = ()
    env_groups: tuple[str, ...] = ()
    # The default environment's requirements, for base "main".
    requirements: Path | None = None
    # A fixed list of test requirements, locked per merge date, for a repository whose
    # pyproject.toml does not declare its test environment (sqlglot keeps it in setup.py).
    env_requirements: tuple[str, ...] = ()
    # The folder under docker/ with the test image's Dockerfile.
    test_docker: str = "black-test"
    # Where the package imports from inside the agent's workspace.
    agent_pythonpath: str = "/work/src"
    # Which probe `proving-ground repro` runs the issue's examples with ("" for none).
    probe: str = ""
    # "python": environments are pip locks and tests run with pytest. "node": an environment
    # is the commit's npm lockfile and Node version, installed with `npm ci` in the image,
    # and the test image runs `test_command`, which writes JUnit to /out/junit.xml.
    stack: str = "python"
    test_command: str = ""
    # Where task statements come from. "github": the issue the pull request closes. "file":
    # <pack>/statements/<number>.json, prepared outside the harness ({"id", "title", "body"}).
    statements: str = "github"
    # What the agent is told the statement is, in its prompt.
    statement_kind: str = "GitHub issue"
    # How long one run of the whole suite may take before it is killed as hung.
    suite_timeout_seconds: int = 600
    # A private target's own folder: pack/, work/ and experiments/ live there, so nothing of
    # the target reaches this repository. None keeps them in this repository.
    root: Path | None = None

    def __post_init__(self) -> None:
        if self.stack not in ("python", "node"):
            raise ValueError(f"{self.name}: unknown stack {self.stack!r}")
        if self.statements not in ("github", "file"):
            raise ValueError(f"{self.name}: unknown statement source {self.statements!r}")
        if self.stack == "node" and not self.test_command:
            raise ValueError(f"{self.name}: a node target needs a test_command")
        if self.stack == "node" and self.base != "merge":
            raise ValueError(f'{self.name}: a node target builds each task at its merge commit (base = "merge")')

    @property
    def work(self) -> Path:
        return self.root / "work" if self.root else WORK

    @property
    def experiments(self) -> Path:
        return self.root / "experiments" if self.root else EXPERIMENTS

    @property
    def clone(self) -> Path:
        """One clone per repository, shared by every pack mined from it."""
        return self.work / self.repo.split("/")[-1]

    @property
    def pack(self) -> Path:
        return self.root / "pack" if self.root else PACKS / self.name

    def workspace(self, number: int) -> Path:
        return self.work / "workspaces" / self.name / f"pr-{number}"

    def tree(self, number: int) -> Path:
        return self.work / "trees" / self.name / f"pr-{number}"

    def runs(self) -> Path:
        return self.work / "runs" / self.name


BLACK = Target(
    name="black",
    repo="psf/black",
    test_image="pg-black-test",
    changelog="CHANGES.md",
    source_prefix="src/",
    tests_prefix="tests/",
    # Needs black installed as a package (entry-point metadata); the suite runs from source.
    env_excluded=frozenset({"tests.test_schema::test_schema_entrypoint"}),
    env_extras=("d",),
    env_groups=("tests",),
    requirements=DOCKER / "black-test" / "requirements.txt",
    probe="black",
)

# The same pull requests, each built at its own merge commit (see spikes/parent-commit).
BLACK_AT_MERGE = replace(BLACK, name="black-at-merge", base="merge", requirements=None)

# tobymao/sqlglot: a SQL parser and transpiler, pure Python. Its tests are unittest
# classes that pytest runs; the C extension's tests are left out (the extension is
# optional and not built). pytest and pytest-xdist are the harness's, locked like the rest.
SQLGLOT = Target(
    name="sqlglot",
    repo="tobymao/sqlglot",
    test_image="pg-sqlglot-test",
    changelog="CHANGELOG.md",
    source_prefix="sqlglot/",
    tests_prefix="tests/",
    env_excluded=frozenset(),
    base="merge",
    env_requirements=("duckdb", "pandas", "python-dateutil", "pytz", "pytest", "pytest-xdist"),
    test_docker="sqlglot-test",
    agent_pythonpath="/work",
    probe="sqlglot",
)


def target_from_table(name: str, table: dict[str, Any]) -> Target:
    """A Target from one table of a local targets file."""
    known = {f.name for f in fields(Target)}
    unknown = set(table) - known
    if unknown:
        raise ValueError(f"target {name}: unknown settings {sorted(unknown)}")
    values = dict(table)
    values["env_excluded"] = frozenset(values.get("env_excluded", ()))
    for key in ("env_extras", "env_groups", "env_requirements"):
        if key in values:
            values[key] = tuple(values[key])
    for key in ("root", "requirements"):
        if key in values:
            values[key] = Path(values[key]).expanduser()
    return Target(name=name, **values)


def local_targets(path: Path = LOCAL_TARGETS) -> dict[str, Target]:
    """The private targets in the local file, one table each: [targets.<name>]."""
    if not path.exists():
        return {}
    tables = tomllib.loads(path.read_text()).get("targets", {})
    return {name: target_from_table(name, table) for name, table in tables.items()}


PUBLIC_TARGETS = {t.name: t for t in (BLACK, BLACK_AT_MERGE, SQLGLOT)}


def all_targets(path: Path = LOCAL_TARGETS) -> dict[str, Target]:
    local = local_targets(path)
    clash = set(local) & set(PUBLIC_TARGETS)
    if clash:
        raise ValueError(f"local targets reuse public names: {sorted(clash)}")
    return PUBLIC_TARGETS | local


TARGETS = all_targets()
