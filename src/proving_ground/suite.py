"""Running a target's test suite in Docker and reading the results."""

from __future__ import annotations

import json
import shlex
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import TimeoutExpired

from proving_ground.shell import sh

SUITE_TIMEOUT_SECONDS = 600


@dataclass
class SuiteResult:
    outcomes: dict[str, str]  # test id -> pass, fail, skip or crash
    seconds: float
    timed_out: bool = False
    # Test files that failed to load, so their tests have no outcome (docker/node's
    # playwright-suite writes them to unloadable.json): file -> the error's first line.
    unloadable: dict[str, str] = field(default_factory=dict)

    @property
    def crashed(self) -> bool:
        return "crash" in self.outcomes.values()

    @property
    def ran(self) -> bool:
        """Whether the run says anything about the code. A run in which a test worker was
        killed (by the machine running out of memory, say) does not: the tests that worker
        held failed for a reason that has nothing to do with the code. A run in which every
        test file failed to load does: none of its tests passed."""
        return bool(self.outcomes or self.unloadable) and not self.crashed


# What Playwright reports for the tests of a worker process that was killed.
WORKER_CRASH = "worker process exited unexpectedly"


def parse_junit(path: Path) -> dict[str, str]:
    """Map each test id (classname::name) to pass, fail, skip or crash. Errors count as fail,
    except a test whose worker process was killed, which is a crash."""
    outcomes: dict[str, str] = {}
    if not path.exists():
        return outcomes
    for case in ET.parse(path).getroot().iter("testcase"):
        test_id = f"{case.get('classname')}::{case.get('name')}"
        problem = case.find("failure") if case.find("failure") is not None else case.find("error")
        if problem is not None:
            text = f"{problem.get('message') or ''} {problem.text or ''}"
            outcomes[test_id] = "crash" if WORKER_CRASH in text else "fail"
        elif case.find("skipped") is not None:
            outcomes[test_id] = "skip"
        else:
            outcomes[test_id] = "pass"
    return outcomes


def run_suite(
    image: str, tree: Path, out: Path, *, pytest_addopts: str | None = None,
    timeout: float = SUITE_TIMEOUT_SECONDS, only: list[str] | None = None,
) -> SuiteResult:  # fmt: skip
    """Run the whole suite on a source tree in a test image (proving_ground.env.test_image).
    A hung suite is killed and reported as timed out. `pytest_addopts` adds pytest options
    that change only what is reported, never which tests run or how. `only` runs just these
    test files, in a node test image (docker/node), which appends them to its test command."""
    out.mkdir(parents=True, exist_ok=True)
    junit = out / "junit.xml"
    junit.unlink(missing_ok=True)
    (out / "unloadable.json").unlink(missing_ok=True)
    name = f"pg-suite-{uuid.uuid4().hex[:12]}"
    cmd = ["nice", "-n", "10", "docker", "run", "--rm", "--name", name]
    if pytest_addopts:
        cmd += ["-e", f"PYTEST_ADDOPTS={pytest_addopts}"]
    if only:
        cmd += ["-e", f"SUITE_ARGS={shlex.join(only)}"]
    cmd += ["-v", f"{tree}:/repo", "-v", f"{out}:/out", image]
    start = time.monotonic()
    try:
        sh(*cmd, check=False, timeout=timeout)
    except TimeoutExpired:
        sh("docker", "kill", name, check=False)
        return SuiteResult({}, time.monotonic() - start, timed_out=True)
    unloadable_file = out / "unloadable.json"
    unloadable = json.loads(unloadable_file.read_text()) if unloadable_file.exists() else {}
    return SuiteResult(parse_junit(junit), time.monotonic() - start, unloadable=unloadable)
