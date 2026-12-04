"""Paths, images and per-repository settings."""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work"  # regenerable: clones, workspaces, run output
PACKS = ROOT / "taskpacks"  # committed: task definitions and baselines
TOKEN_FILE = Path.home() / ".config" / "proving-ground" / "oauth-token"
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

    @property
    def clone(self) -> Path:
        """One clone per repository, shared by every pack mined from it."""
        return WORK / self.repo.split("/")[-1]

    @property
    def pack(self) -> Path:
        return PACKS / self.name

    def workspace(self, number: int) -> Path:
        return WORK / "workspaces" / self.name / f"pr-{number}"

    def tree(self, number: int) -> Path:
        return WORK / "trees" / self.name / f"pr-{number}"

    def runs(self) -> Path:
        return WORK / "runs" / self.name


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

TARGETS = {t.name: t for t in (BLACK, BLACK_AT_MERGE, SQLGLOT)}
