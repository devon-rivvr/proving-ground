"""Paths, images and per-repository settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = ROOT / ".work"  # regenerable: clones, workspaces, run output
PACKS = ROOT / "taskpacks"  # committed: task definitions and baselines
TOKEN_FILE = Path.home() / ".config" / "proving-ground" / "oauth-token"
AGENT_IMAGE = "pg-agent"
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

    @property
    def clone(self) -> Path:
        return WORK / self.name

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
)

TARGETS = {t.name: t for t in (BLACK,)}
