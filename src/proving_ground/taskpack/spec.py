"""Task statement check: is every FAIL_TO_PASS test specified by the issue?

A hidden test that checks behavior the issue never asks for grades the agent on
something it could not know. A judge model labels each test. Tasks with an unspecified
test stay in the pack but are reported apart from the headline metric, which uses only
fully specified tasks. People review the labels on the first batch to check the judge.
"""

from __future__ import annotations

import ast
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.claude import run_claude
from proving_ground.config import Target
from proving_ground.shell import git_ok, sh
from proving_ground.taskpack.model import Task
from proving_ground.taskpack.testids import split_test_id

JUDGE_MODEL = "claude-haiku-5-5"
PROMPT_VERSION = "spec-v1"
MAX_SOURCE_CHARS = 30_000
PARALLEL_JUDGES = 4

SYSTEM_PROMPT = """You review tasks for a coding-agent benchmark. Each task gives an agent a GitHub \
issue and the repository as it was before the fix. The agent never sees the tests. Its change is \
graded by hidden tests that the original fix added or changed.

You get the issue and one hidden test: its code, and the data file it reads, if any. Decide whether \
the test is specified by the issue: would a competent engineer who reads only the issue and the \
codebase, and makes a reasonable fix, pass this test?

Answer specified when every behavior the test checks is stated in the issue or follows directly \
from fixing what the issue describes.

Answer not specified when the test checks something the issue does not ask for and a reasonable fix \
could get wrong. Examples: a separate scenario the issue never mentions; an exact message, name, \
option or interface the issue does not give; one of several reasonable outputs that the issue does \
not choose between.

For formatter tests, the data file holds input code and the exact expected output. Inputs that the \
issue's described behavior does not determine make the test not specified.

Judge only what is required, not how hard the fix is. Details that any reasonable fix would get \
right do not make a test not specified."""

SCHEMA = {
    "type": "object",
    "properties": {
        "behaviors_checked": {"type": "array", "items": {"type": "string"}},
        "behaviors_not_in_issue": {"type": "array", "items": {"type": "string"}},
        "specified": {"type": "boolean"},
        "reason": {"type": "string"},
    },
    "required": ["behaviors_checked", "behaviors_not_in_issue", "specified", "reason"],
    "additionalProperties": False,
}


@dataclass
class Unit:
    """One piece of test code (plus its data file), shared by one or more test ids."""

    key: str
    source: str
    tests: list[str] = field(default_factory=list)


def function_source(module_text: str, class_name: str | None, func: str) -> str | None:
    """Source of a test function or method, decorators included."""
    tree = ast.parse(module_text)
    scope: list[ast.stmt] = tree.body
    if class_name:
        cls = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name), None)
        if cls is None:
            return None
        scope = cls.body
    node = next((n for n in scope if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == func), None)
    if node is None or node.end_lineno is None:
        return None
    start = min([d.lineno for d in node.decorator_list] + [node.lineno])
    return "\n".join(module_text.splitlines()[start - 1 : node.end_lineno])


def data_file_for(param: str | None, test_files: list[str]) -> str | None:
    """The data file a parametrized test reads, matched by file stem."""
    if not param:
        return None
    for path in test_files:
        stem = Path(path).stem
        if param == stem or param.startswith(stem + "-"):
            return path
    return None


def show(clone: Path, rev: str, path: str) -> str | None:
    if not git_ok("cat-file", "-e", f"{rev}:{path}", cwd=clone):
        return None
    return sh("git", "show", f"{rev}:{path}", cwd=clone).stdout


def units_for(target: Target, task: Task) -> list[Unit]:
    units: dict[str, Unit] = {}
    for test_id in task.fail_to_pass:
        dotted, func, param = split_test_id(test_id)
        parts = dotted.split(".")
        module_path, class_name, module_text = None, None, None
        for i in range(len(parts), 0, -1):
            candidate = "/".join(parts[:i]) + ".py"
            module_text = show(target.clone, task.base_head, candidate)
            if module_text is not None:
                module_path, class_name = candidate, ".".join(parts[i:]) or None
                break
        if module_path is None or module_text is None:
            raise ValueError(f"cannot find the module for {test_id}")
        data = data_file_for(param, task.test_files)
        key = f"{module_path}::{class_name + '.' if class_name else ''}{func}" + (f" + {data}" if data else "")
        if key not in units:
            code = function_source(module_text, class_name, func) or f"# source of {func} not found"
            source = f"# {module_path}\n{code}"
            if data:
                source += f"\n\n# Data file: {data}\n{show(target.clone, task.base_head, data) or ''}"
            if len(source) > MAX_SOURCE_CHARS:
                source = source[:MAX_SOURCE_CHARS] + "\n# [truncated]"
            units[key] = Unit(key=key, source=source)
        units[key].tests.append(test_id)
    return list(units.values())


def judge(task: Task, unit: Unit) -> dict[str, Any]:
    prompt = (
        f"<issue>\n{task.statement}\n</issue>\n\n"
        f'<hidden_test ids="{", ".join(unit.tests)}">\n{unit.source}\n</hidden_test>'
    )
    args = [
        "--model", JUDGE_MODEL, "--tools", "", "--no-session-persistence",
        "--system-prompt", SYSTEM_PROMPT, "--json-schema", json.dumps(SCHEMA),
        "--output-format", "json",
    ]  # fmt: skip
    proc = run_claude(args, prompt, timeout=300)
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"judge returned no JSON for {unit.key}: {proc.stderr[-500:]}") from e
    label = out.get("structured_output")
    if out.get("is_error") or not isinstance(label, dict):
        raise RuntimeError(f"judge failed for {unit.key}: {str(out.get('result'))[:500]}")
    return label


def check_task(target: Target, task: Task) -> dict[str, Any]:
    units = units_for(target, task)
    with ThreadPoolExecutor(PARALLEL_JUDGES) as pool:
        labels = list(pool.map(lambda u: judge(task, u), units))
    return {
        "judge_model": JUDGE_MODEL,
        "prompt_version": PROMPT_VERSION,
        "judged_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fully_specified": all(label["specified"] for label in labels),
        "units": [{"key": u.key, "tests": u.tests, **label} for u, label in zip(units, labels, strict=True)],
        "review": None,  # filled in when people review the labels
    }
