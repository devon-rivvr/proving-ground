"""Running a target's test suite in Docker and reading the results."""

from __future__ import annotations

import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from subprocess import TimeoutExpired

from proving_ground.shell import sh

SUITE_TIMEOUT_SECONDS = 600


@dataclass
class SuiteResult:
    outcomes: dict[str, str]  # test id -> pass, fail or skip
    seconds: float
    timed_out: bool = False

    @property
    def ran(self) -> bool:
        return bool(self.outcomes)


def parse_junit(path: Path) -> dict[str, str]:
    """Map each test id (classname::name) to pass, fail or skip. Errors count as fail."""
    outcomes: dict[str, str] = {}
    if not path.exists():
        return outcomes
    for case in ET.parse(path).getroot().iter("testcase"):
        test_id = f"{case.get('classname')}::{case.get('name')}"
        if case.find("failure") is not None or case.find("error") is not None:
            outcomes[test_id] = "fail"
        elif case.find("skipped") is not None:
            outcomes[test_id] = "skip"
        else:
            outcomes[test_id] = "pass"
    return outcomes


def run_suite(image: str, tree: Path, out: Path, *, pytest_addopts: str | None = None) -> SuiteResult:
    """Run the whole suite on a source tree in a test image (proving_ground.env.test_image).
    A hung suite is killed and reported as timed out. `pytest_addopts` adds pytest options
    that change only what is reported, never which tests run or how."""
    out.mkdir(parents=True, exist_ok=True)
    junit = out / "junit.xml"
    junit.unlink(missing_ok=True)
    name = f"pg-suite-{uuid.uuid4().hex[:12]}"
    cmd = ["nice", "-n", "10", "docker", "run", "--rm", "--name", name]
    if pytest_addopts:
        cmd += ["-e", f"PYTEST_ADDOPTS={pytest_addopts}"]
    cmd += ["-v", f"{tree}:/repo", "-v", f"{out}:/out", image]
    start = time.monotonic()
    try:
        sh(*cmd, check=False, timeout=SUITE_TIMEOUT_SECONDS)
    except TimeoutExpired:
        sh("docker", "kill", name, check=False)
        return SuiteResult({}, time.monotonic() - start, timed_out=True)
    return SuiteResult(parse_junit(junit), time.monotonic() - start)
