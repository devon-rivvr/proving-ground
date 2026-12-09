"""Why each FAIL_TO_PASS test fails on the code before the fix.

The task statement judge holds a test against the issue. But a test often checks more
than the fix changes: a formatter data file can hold dozens of cases, most of which
already pass before the fix. The failure output on the pre-fix code shows what the fix
must actually change, and that is what the issue has to specify.

The failures come from the grader's own path: the pre-fix workspace with the tests folder
restored from the task's base commit, run in the task's test image. They are cached in
<work>/evidence/<pack>/<task>.json, keyed by the base commit.
"""

from __future__ import annotations

import json
import re
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from proving_ground.config import Target
from proving_ground.env import test_image
from proving_ground.runner import reset_tests
from proving_ground.suite import CRASH_RETRY, parse_junit, run_suite
from proving_ground.taskpack.model import Task

MAX_FAILURE_CHARS = 6_000
# Short tracebacks, and each test's captured output in the JUnit file: black's format
# tests print the expected-against-actual diff to stderr rather than into the assertion.
REPORTING = "--tb=short -o junit_logging=all"
DIFF_HEADER = "--- expected\n+++ actual"
# Noise in a test's captured output: pytest's section headers, and progress lines such as
# "uuuu [  1%]" that unittest subtests leave behind.
SECTION_HEADER = re.compile(r"^-+ Captured \w+ -+$")
PROGRESS = re.compile(r"^[.uFEsxX]{3,}(\s+\[\s*\d+%\])?$|^[.uFEsxX]+\s+\[\s*\d+%\]$")


def captured_output(case: ET.Element) -> str:
    """A test case's stdout and stderr, without pytest's section headers and progress lines."""
    raw = (case.findtext("system-out") or "") + (case.findtext("system-err") or "")
    lines = [line for line in raw.splitlines() if not SECTION_HEADER.match(line.strip())]
    lines = [line for line in lines if not PROGRESS.match(line.strip())]
    return "\n".join(lines).strip()


def failure_messages(junit: Path) -> dict[str, str]:
    """Map each failing or erroring test id (classname::name) to its failure text."""
    messages: dict[str, str] = {}
    if not junit.exists():
        return messages
    for case in ET.parse(junit).getroot().iter("testcase"):
        node = case.find("failure")
        if node is None:
            node = case.find("error")
        if node is not None:
            text = node.text or node.get("message") or ""
            stdout = captured_output(case)
            if DIFF_HEADER in stdout:  # keep the source diff, not the syntax tree diff before it
                text += "\n\nCaptured output:\n" + stdout[stdout.rindex(DIFF_HEADER) :]
            elif stdout:
                text += "\n\nCaptured output:\n" + stdout[-2000:]
            messages[f"{case.get('classname')}::{case.get('name')}"] = text
    return messages


def collection_error(messages: dict[str, str], test: str) -> str | None:
    """A test whose module cannot even be imported has no result of its own; pytest reports
    one collection error for the module (classname empty, name the dotted module)."""
    module = test.split("::", 1)[0]
    candidates = [module, *(module.rsplit(".", i)[0] for i in (1, 2) if module.count(".") >= i)]
    for name in candidates:
        if f"::{name}" in messages:
            return "The test module failed to load:\n" + messages[f"::{name}"]
    return None


def cache_path(target: Target, task: Task) -> Path:
    return target.work / "evidence" / target.name / f"{task.number}.json"


def failures_at_base(target: Target, task: Task) -> dict[str, str]:
    """Each FAIL_TO_PASS test's failure text on the pre-fix code, with the hidden tests in place."""
    path = cache_path(target, task)
    if path.exists():
        cached = json.loads(path.read_text())
        if cached["base_head"] == task.base_head:
            return cached["failures"]
    folder = target.runs() / "evidence" / str(task.number)
    shutil.rmtree(folder, ignore_errors=True)
    tree = folder / "tree"
    shutil.copytree(target.workspace(task.number), tree, ignore=shutil.ignore_patterns(".git"))
    reset_tests(target.clone, task.base_head, target.tests_prefix, tree)
    result = run_suite(test_image(target, task.env), tree, folder / "out", pytest_addopts=REPORTING)
    if not result.ran:
        raise RuntimeError(f"#{task.number}: the suite did not run on the pre-fix code")
    messages = failure_messages(folder / "out" / "junit.xml")
    failures = {}
    for test in task.fail_to_pass:
        if result.outcomes.get(test) == "pass":
            raise RuntimeError(f"#{task.number}: {test} passes on the pre-fix code")
        failures[test] = messages.get(test) or collection_error(messages, test) or "(no failure text)"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"base_head": task.base_head, "failures": failures}, indent=1) + "\n")
    shutil.rmtree(folder, ignore_errors=True)
    return failures


def node_failures_at_base(target: Target, task: Task) -> dict[str, str]:
    """For a node target, each FAIL_TO_PASS test's failure in the build's no-op run (the
    code before the fix with the pull request's tests in place), which the build keeps. A
    test in a spec file that could not load gets the load error: that is what the fix must
    change, usually a module it creates."""
    folder = target.work / "out" / target.name / f"pr-{task.number}" / "noop"
    junit = folder / "junit.xml"
    if not junit.exists():
        raise RuntimeError(f"#{task.number}: the build's no-op run is missing; build the task again")
    messages = failure_messages(junit)
    retry = folder / CRASH_RETRY / "junit.xml"
    if retry.exists():  # spec files run again after a worker was killed (suite.run_suite)
        rerun = parse_junit(retry)
        messages = {t: m for t, m in messages.items() if t not in rerun} | failure_messages(retry)
    unloadable_file = folder / "unloadable.json"
    unloadable = json.loads(unloadable_file.read_text()) if unloadable_file.exists() else {}
    by_spec = {path.split("/" + target.tests_prefix, 1)[-1]: error for path, error in unloadable.items()}
    failures = {}
    for test in task.fail_to_pass:
        spec = test.split("::", 1)[0]
        load_error = by_spec.get(spec) or by_spec.get(spec.removeprefix(target.tests_prefix))
        if test in messages:
            failures[test] = messages[test]
        elif load_error:
            failures[test] = f"The spec file could not load, so the test did not run: {load_error}"
        else:
            failures[test] = "(no failure text)"
    return failures


def unit_failure(failures: dict[str, str], tests: list[str]) -> str:
    """The failure text for a unit's tests, each test once, trimmed to a readable size."""
    parts = []
    for test in tests:
        text = failures.get(test, "(no failure text)")
        parts.append(f"## {test}\n{text}")
    joined = "\n\n".join(parts)
    if len(joined) > MAX_FAILURE_CHARS:
        joined = joined[:MAX_FAILURE_CHARS] + "\n[truncated]"
    return joined
