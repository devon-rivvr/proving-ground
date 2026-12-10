"""Task statement check: is every FAIL_TO_PASS test specified by the issue?

A hidden test that checks behavior the issue never asks for grades the agent on
something it could not know. A judge model labels each test. Tasks with an unspecified
test stay in the pack but are reported apart from the headline metric, which uses only
fully specified tasks. People review the labels on the first batch to check the judge.
"""

from __future__ import annotations

import ast
import difflib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.claude import run_claude
from proving_ground.config import TARGETS, Target
from proving_ground.env import agent_image
from proving_ground.shell import git_ok, sh
from proving_ground.taskpack import evidence
from proving_ground.taskpack.model import Task
from proving_ground.taskpack.testids import is_test_module, split_test_id, string_literals, test_functions

JUDGE_MODEL = "claude-haiku-5-5"
PROMPT_VERSION = "spec-v4"  # measured against spec-v2 in spikes/judge-v3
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
right do not make a test not specified.

You also get the change the original pull request made to this test: a diff from the test as it \
was before the fix to the test as it is now. Content outside that diff existed before the fix and \
already passed, so it is not a requirement of this task. Judge only the behavior the diff adds or \
changes."""

# spec-v3 adds the test's failure on the code before the fix (proving_ground.taskpack.evidence).
# On the first two packs the judge's most common error was objecting to parts of a test that
# already pass before the fix; the failure shows which parts the fix must change.
FAILURE_GUIDANCE = """

You also get the test's failure on the code before the fix, run with the hidden test in place. It \
shows what the fix must change: for a formatter test, the lines where the output before the fix \
differs from the expected output; for other tests, the assertion or error that fails. Parts of the \
test that already pass before the fix are not requirements of this task, even if the issue never \
mentions them. Judge whether the issue specifies the changes the failure shows. If the failure turns \
on an exact message, name, signature, exit code or value that the issue does not give and a \
reasonable fix could choose differently, the test is not specified. A test stops at its first failed \
assertion, so judge any later assertions from the test code and the diff."""

# spec-v4 also lets the judge read the code before the fix. On the dev half of the
# black-at-merge pack, most of spec-v3's errors were claims about the code it could not
# check: where a message is built, whether a string or a function already exists.
CODE_GUIDANCE = """

The repository as it was before the fix is in the current directory, and you can read it with the \
Read, Grep and Glob tools; it does not contain the hidden tests. Before deciding, check every claim \
your decision depends on: where a message, function or option the test uses is defined and what it \
does now, and whether a string the test expects already exists. A test that needs a new name, \
signature, message or option that neither the issue nor the code gives is not specified. A test whose \
expectation follows from the code's existing behavior once the issue's bug is fixed is specified."""

# spec-ts-v1: spec-v4's question for a node target, whose statements are tickets and may end
# with an interface section (taskpack.interface), and whose hidden tests are spec files.
TS_SYSTEM_PROMPT = """You review tasks for a coding-agent benchmark. Each task gives an agent a \
ticket and the repository as it was before the fix. The agent never sees the tests. Its change is \
graded by hidden tests that the original fix added or changed.

You get the ticket and one hidden spec file: its code, and any test support files the fix changed. \
Decide whether the spec is specified by the ticket: would a competent engineer who reads only the \
ticket and the codebase, and makes a reasonable fix, pass every test in it?

Answer specified when every behavior the spec checks is stated in the ticket or follows directly \
from doing what the ticket asks.

Answer not specified when the spec checks something the ticket does not ask for and a reasonable fix \
could get wrong. Examples: a separate scenario the ticket never mentions; an exact message, value, \
file path, export name or function signature the ticket does not give; one of several reasonable \
outputs that the ticket does not choose between.

The ticket may end with a section headed "The interface the tests use". It lists file paths, names \
and signatures the tests use that the fix adds or changes. Treat everything it lists as given: a \
spec that needs only those names and signatures is not unspecified for needing them. It says nothing \
about behavior, so behavior must still come from the rest of the ticket or the code.

A spec that reads source files as text and checks how the code is written (a string in a file, an \
import, a call, a file's name) is not specified unless the ticket gives exactly that text.

Judge only what is required, not how hard the fix is. Details that any reasonable fix would get \
right do not make a spec not specified.

You also get the change the original pull request made to this spec: a diff from the spec as it was \
before the fix to the spec as it is now. Content outside that diff existed before the fix and already \
passed, so it is not a requirement of this task. Judge only the behavior the diff adds or changes."""

TS_FAILURE_GUIDANCE = """

You also get each failing test's failure on the code before the fix, run with the hidden spec in \
place. It shows what the fix must change. A spec that could not load at all (usually because it \
imports a module the fix creates) fails every test with the load error; then judge from the spec \
code and the diff. If the failure turns on an exact message, name, signature or value that the \
ticket does not give and a reasonable fix could choose differently, the spec is not specified."""

SYSTEM_PROMPTS = {
    "spec-v2": SYSTEM_PROMPT,
    "spec-v3": SYSTEM_PROMPT + FAILURE_GUIDANCE,
    "spec-v4": SYSTEM_PROMPT + FAILURE_GUIDANCE + CODE_GUIDANCE,
    "spec-ts-v1": TS_SYSTEM_PROMPT + TS_FAILURE_GUIDANCE + CODE_GUIDANCE.replace("the issue", "the ticket"),
}
NEEDS_FAILURE = {"spec-v3", "spec-v4", "spec-ts-v1"}
READS_CODE = {"spec-v4", "spec-ts-v1"}
TS_PROMPT_VERSION = "spec-ts-v1"


def version_for(target: Target) -> str:
    return TS_PROMPT_VERSION if target.stack == "node" else PROMPT_VERSION


JUDGE_MAX_TURNS = 30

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
    change: str = ""  # the pull request's diff to this test and its data file
    new_strings: list[str] = field(default_factory=list)  # see strings_not_in_issue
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


def data_files_for(param: str | None, test_files: list[str], literals: set[str]) -> list[str]:
    """The data files the pull request touched that a test reads: the file a parametrized
    test takes its case from (test_x[case]), matched by file stem, or else the files the
    test function names in a string (`literals`), as sqlglot's check_file("simplify") reads
    tests/fixtures/optimizer/simplify.sql. The same rule links tests to a pull request
    (testids.PrTests)."""
    data = [p for p in test_files if not is_test_module(p)]
    if param:
        return [p for p in data if param == Path(p).stem or param.startswith(Path(p).stem + "-")][:1]
    stems = {Path(text).stem for text in literals if text}
    return [p for p in data if Path(p).stem in stems]


def function_literals(module_text: str, class_name: str | None, func: str) -> set[str]:
    """The string literals in a test function, read from the parsed module (a function cut
    out of its module may not parse on its own, for example around a multi-line string)."""
    node = test_functions(module_text).get(f"{class_name}.{func}" if class_name else func)
    return string_literals(node) if node is not None else set()


def show(clone: Path, rev: str, path: str) -> str | None:
    if not git_ok("cat-file", "-e", f"{rev}:{path}", cwd=clone):
        return None
    return sh("git", "show", f"{rev}:{path}", cwd=clone).stdout


def same_test_files(a: Task, b: Task) -> bool:
    """Whether the pull request's test files read the same at both tasks' starting commits."""
    clone = TARGETS[a.target].clone
    return a.test_files == b.test_files and all(
        show(clone, a.base_head, f) == show(clone, b.base_head, f) for f in a.test_files
    )


def is_text(content: str) -> bool:
    """Whether git output is text a prompt can carry: a binary file, such as a screenshot,
    holds NUL bytes or bytes that are not UTF-8, which decode to surrogate escapes."""
    try:
        content.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return "\x00" not in content


def read_or_empty(path: Path) -> str:
    return path.read_text(errors="ignore") if path.is_file() else ""


def unified(before: str, after: str, name: str) -> str:
    """A unified diff; a test that did not exist before shows as all additions."""

    def lines(text: str) -> list[str]:
        return [line + "\n" for line in text.splitlines()]

    diff = difflib.unified_diff(lines(before), lines(after), f"{name} (before)", f"{name} (after)")
    return "".join(diff)


def truncate(text: str) -> str:
    return text if len(text) <= MAX_SOURCE_CHARS else text[:MAX_SOURCE_CHARS] + "\n# [truncated]"


STRING_LITERAL = re.compile(r'"([^"\\\n]{6,})"|\'([^\'\\\n]{6,})\'')


def strings_not_in_issue(test_diff: str, statement: str, source: str) -> list[str]:
    """Message-like strings the pull request added to a test that neither the issue nor the
    pre-fix source contains, such as an exact error message the test asserts.

    A test that pins a string the agent has never seen is often not specified, so a unit
    with such strings goes to a person even when the judge calls it specified. Only the
    test function's own added lines count (data files are expected to be new), and
    f-string fragments are skipped.
    """
    found = set()
    for line in test_diff.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        for match in STRING_LITERAL.finditer(line[1:]):
            text = match.group(1) or match.group(2)
            if "{" in text or not re.search(r"[A-Za-z]", text):
                continue
            if " " in text or text.endswith(("...", "!", ".")):
                found.add(text)
    return sorted(t for t in found if t not in statement and t not in source)


SOURCE_SUFFIXES = {"python": (".py",), "node": (".ts", ".tsx", ".js", ".jsx", ".mjs", ".sql")}


def source_corpus(tree: Path, prefix: str, suffixes: tuple[str, ...] = (".py",)) -> str:
    paths = sorted(p for p in (tree / prefix).rglob("*") if p.suffix in suffixes and p.is_file())
    return "\n".join(p.read_text(errors="ignore") for p in paths)


def node_units_for(target: Target, task: Task) -> list[Unit]:
    """For a node target, one unit per hidden spec file: its FAIL_TO_PASS tests, the spec as
    it is at the merge commit, its change, and the test support files the fix changed
    (helpers and fixtures the spec may use), which grading restores like the spec."""
    workspace = target.workspace(task.number)
    corpus = source_corpus(workspace, target.source_prefix, SOURCE_SUFFIXES["node"])
    support = [f for f in task.test_files if not re.search(r"\.(spec|test)\.[cm]?[jt]sx?$", f)]
    by_spec: dict[str, list[str]] = {}
    for test_id in task.fail_to_pass:
        spec = test_id.split("::", 1)[0]
        by_spec.setdefault(spec if spec.startswith(target.tests_prefix) else target.tests_prefix + spec, []).append(
            test_id
        )
    units = []
    for spec, tests in sorted(by_spec.items()):
        text = show(target.clone, task.base_head, spec)
        if text is None:
            raise ValueError(f"cannot find {spec} at {task.base_head[:12]}")
        change = unified(read_or_empty(workspace / spec), text, spec)
        new_strings = strings_not_in_issue(change, task.statement, corpus)
        source = f"// {spec}\n{text}"
        for path in support:
            after = show(target.clone, task.base_head, path) or ""
            if not is_text(after):
                source += f"\n\n// Test support file: {path} (binary, not shown)"
                change += f"Binary test support file changed: {path}\n"
                continue
            source += f"\n\n// Test support file: {path}\n{after}"
            change += unified(read_or_empty(workspace / path), after, path)
        units.append(Unit(key=spec, source=truncate(source), change=truncate(change or "(no change)"),
                          new_strings=new_strings, tests=sorted(tests)))  # fmt: skip
    return units


def units_for(target: Target, task: Task) -> list[Unit]:
    if target.stack == "node":
        return node_units_for(target, task)
    units: dict[str, Unit] = {}
    corpus = source_corpus(target.workspace(task.number), target.source_prefix)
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
        code = function_source(module_text, class_name, func)
        if code is None:
            raise ValueError(f"cannot find the source of {test_id} in {module_path}")
        data_files = data_files_for(param, task.test_files, function_literals(module_text, class_name, func))
        key = f"{module_path}::{class_name + '.' if class_name else ''}{func}" + "".join(f" + {d}" for d in data_files)
        if key not in units:
            source = f"# {module_path}\n{code}"
            before_module = read_or_empty(target.workspace(task.number) / module_path)
            change = unified(function_source(before_module, class_name, func) or "", code, f"{module_path}::{func}")
            new_strings = strings_not_in_issue(change, task.statement, corpus)
            for data in data_files:
                data_text = show(target.clone, task.base_head, data) or ""
                source += f"\n\n# Data file: {data}\n{data_text}"
                change += unified(read_or_empty(target.workspace(task.number) / data), data_text, data)
            units[key] = Unit(
                key=key, source=truncate(source), change=truncate(change or "(no change)"), new_strings=new_strings
            )
        units[key].tests.append(test_id)
    return list(units.values())


def judge(
    task: Task, unit: Unit, version: str = PROMPT_VERSION, failure: str | None = None, workspace: Path | None = None,
    *, statement: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    """Label one unit. `statement` replaces the task's statement, to judge another version of
    it (a ticket with its interface section, say)."""
    tag = "ticket" if version == TS_PROMPT_VERSION else "issue"
    prompt = (
        f"<{tag}>\n{statement if statement is not None else task.statement}\n</{tag}>\n\n"
        f'<hidden_test ids="{", ".join(unit.tests)}">\n{unit.source}\n</hidden_test>\n\n'
        f"<change_made_by_the_pull_request>\n{unit.change}\n</change_made_by_the_pull_request>"
    )
    if version in NEEDS_FAILURE:
        if failure is None:
            raise ValueError(f"{version} needs the test's failure before the fix")
        prompt += f"\n\n<failure_before_fix>\n{failure}\n</failure_before_fix>"
    args = [
        "--model", JUDGE_MODEL, "--tools", "", "--no-session-persistence",
        "--system-prompt", SYSTEM_PROMPTS[version], "--json-schema", json.dumps(SCHEMA),
        "--output-format", "json",
    ]  # fmt: skip
    mounts = None
    if version in READS_CODE:
        if workspace is None:
            raise ValueError(f"{version} needs the pre-fix workspace")
        tools = "Read,Grep,Glob"
        args[args.index("--tools") + 1] = tools
        args += ["--allowedTools", tools, "--max-turns", str(JUDGE_MAX_TURNS)]
        mounts = {workspace: "/work:ro"}
    # The task's own agent image has the CLI; the black-at-merge pack has no default image.
    proc = run_claude(args, prompt, mounts=mounts, timeout=600, image=agent_image(task.env))
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"judge returned no JSON for {unit.key}: {proc.stderr[-500:]}") from e
    label = out.get("structured_output")
    if out.get("is_error") or not isinstance(label, dict):
        raise RuntimeError(f"judge failed for {unit.key}: {str(out.get('result'))[:500]}")
    return label


def judge_units(
    target: Target, task: Task, version: str = PROMPT_VERSION, statement: str | None = None
) -> list[tuple[Unit, dict[str, Any]]]:
    """Every unit of the task with the judge's label, under one prompt version."""
    units = units_for(target, task)
    failures: dict[str, str] = {}
    if version in NEEDS_FAILURE:
        failures = (
            evidence.node_failures_at_base(target, task)
            if target.stack == "node"
            else evidence.failures_at_base(target, task)
        )
    workspace = target.workspace(task.number) if version in READS_CODE else None

    def one(unit: Unit) -> dict[str, Any]:
        failure = evidence.unit_failure(failures, unit.tests) if version in NEEDS_FAILURE else None
        return judge(task, unit, version, failure, workspace, statement=statement)

    with ThreadPoolExecutor(PARALLEL_JUDGES) as pool:
        labels = list(pool.map(one, units))
    return list(zip(units, labels, strict=True))


def check_task(
    target: Target, task: Task, version: str = PROMPT_VERSION, *, statement: str | None = None
) -> dict[str, Any]:
    judged = judge_units(target, task, version, statement)
    units = [u for u, _ in judged]
    labels = [label for _, label in judged]
    return {
        "judge_model": JUDGE_MODEL,
        "prompt_version": version,
        "judged_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fully_specified": all(label["specified"] for label in labels),
        "units": [
            {"key": u.key, "tests": u.tests, "new_strings": u.new_strings, **label}
            for u, label in zip(units, labels, strict=True)
        ],
        # Units a person must look at: the judge says specified, but the test pins strings the issue never gives.
        "needs_review": [u.key for u, label in zip(units, labels, strict=True) if label["specified"] and u.new_strings],
        "review": None,  # filled in when people review the labels
    }


def review_packet(target: Target, task: Task) -> str:
    """A blind review packet for one task: what the judge sees, without any label.

    A reviewer labels each unit with the same question the judge answers, and may read
    the task's workspace (the code before the fix). Comparing the reviewers' labels with
    the judge's checks the judge on this batch.
    """
    out = [
        f"# Task #{task.number}",
        "",
        f"Workspace (the code before the fix): {target.workspace(task.number)}",
        "",
        "## Issue",
        "",
        task.statement,
        "",
    ]
    for unit in units_for(target, task):
        out += [
            f"## Unit `{unit.key}`",
            "",
            f"Test ids: {', '.join(unit.tests)}",
            "",
            "### Hidden test",
            "",
            "```",
            unit.source,
            "```",
            "",
            "### Change the pull request made to this test",
            "",
            "```diff",
            unit.change,
            "```",
            "",
        ]
    return "\n".join(out)
