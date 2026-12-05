"""Rewrite the issue: add to a task's issue the details its hidden tests check and it leaves open.

e002 found that agents pass the tests an issue specifies far more often than the tests it
does not. Rewriting the issue tests whether that is cause or correlation: the same task, the
same model, with the issue as written or with the missing details added.

A writer model reads the issue, each hidden test with the pull request's change to it and its
failure before the fix, the reviewed label of each test, and the code before the fix. It never
sees the fix. It writes an addition that states only the behavior the tests check and the issue
leaves open (expected outputs, exact messages, public names the tests call), appended under the
issue's own text, which stays unchanged.

Three checks run on every addition:
- the task statement judge (spec-v4) labels every unit again with the rewritten issue, and
  every unit must now be specified;
- a mechanical check flags any file the fix changes, or function or class it defines or edits,
  that the addition names but neither the issue nor the hidden tests do;
- a hint check (a second model, which sees the fix) flags any sentence that says where or how
  to change the code rather than what the behavior should be.
A failed check sends the addition back to the writer once with the problems; if it still fails,
the task is left out and reported.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.claude import run_claude
from proving_ground.config import Target
from proving_ground.env import agent_image
from proving_ground.shell import sh
from proving_ground.taskpack import evidence, spec
from proving_ground.taskpack.model import Task, write_json
from proving_ground.taskpack.report import unit_label

VERSION = "rewrite-v1"
WRITER_MODEL = "claude-opus-5-5"
HINT_MODEL = "claude-sonnet-5-5"
WRITER_MAX_TURNS = 40
MAX_FIX_CHARS = 40_000
HEADING = "**More detail on the expected behavior**"

WRITER_PROMPT = """You help write better bug reports for a coding-agent benchmark. Each task gives an \
agent a GitHub issue and the repository as it was before the fix. The agent never sees the tests. \
Its change is graded by hidden tests that the original fix added or changed.

Reviewers found that this issue leaves open some behavior the hidden tests check, so a competent \
engineer who reads only the issue and makes a reasonable fix could still fail them. Your job is to \
write a short addition to the issue, as its reporter would, that closes exactly those gaps. It will \
be appended under the issue's own text, which stays unchanged.

You get the issue, and for each hidden test: its code, the change the pull request made to it, its \
failure on the code before the fix, and the reviewers' label (specified or not) with their reason. \
The repository as it was before the fix is in the current directory; read it with Read, Grep and \
Glob to see what the code already does, so that you add only what is not already determined. You \
never see the fix, and you must not guess at it.

Rules:
- Add only behavior that a hidden test labeled not specified checks and the issue leaves open: the \
expected result for each input the test checks that the issue does not cover, the exact text of a \
message, the exact name and arguments of a function, option or class that the test calls and the \
code does not have yet, and the choice the test makes among reasonable outputs.
- Describe behavior from the outside: inputs and the exact expected outputs, errors or messages, in \
the style of the issue (for example, a SQL statement and what it should become in a dialect, or the \
source code a formatter is given and what it should print).
- Never say which file, function, class, method or line to change, how to implement the change, or \
why the code fails now. Name an existing internal function only if a hidden test calls it directly.
- Do not mention tests or that you saw them. Write the cases as expected behavior.
- Do not repeat what the issue already says, and do not add anything the hidden tests do not check. \
Tests labeled specified need nothing.
- Keep it as short as the details allow: a list of cases is fine.
- If a gap cannot be closed without describing the fix itself (where or how to change the code), \
say so in cannot_specify instead of writing it.

Return the addition as Markdown in `addition`, without a heading (one is added), and for each test \
labeled not specified, what you added for it in `units_addressed`."""

WRITER_SCHEMA = {
    "type": "object",
    "properties": {
        "addition": {"type": "string"},
        "units_addressed": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "added": {"type": "string"}},
                "required": ["key", "added"],
                "additionalProperties": False,
            },
        },
        "cannot_specify": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "why": {"type": "string"}},
                "required": ["key", "why"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["addition", "units_addressed", "cannot_specify"],
    "additionalProperties": False,
}

HINT_PROMPT = """You check additions to bug reports for a coding-agent benchmark. An agent will fix \
the issue from its text alone. A writer has added details about the behavior the fix must have. The \
addition may state inputs, exact expected outputs, exact messages, and the names and arguments of \
public functions or options a user calls. It must not help with the implementation.

You get the issue, the addition, and the fix that was actually merged (only so you can recognize \
hints; behavior the fix happens to produce is fine to state). List every sentence or phrase of the \
addition that tells the agent where or how to change the code: a file, module, function, class, \
method or line to edit, an internal helper to use, a technique or data structure, or the cause of \
the bug in the code. Do not list statements of input and expected output, even when they are very \
precise. Return an empty list if there are none."""

HINT_SCHEMA = {
    "type": "object",
    "properties": {
        "hints": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "why": {"type": "string"}},
                "required": ["text", "why"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["hints"],
    "additionalProperties": False,
}


def path(target: Target, number: int) -> Path:
    return target.pack / "rewrites" / VERSION / f"{number}.json"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def rewritten_body(task: Task, addition: str) -> str:
    return f"{task.issue_body.rstrip()}\n\n{HEADING}\n\n{addition.strip()}\n"


def rewritten_task(task: Task, addition: str) -> Task:
    return replace(task, issue_body=rewritten_body(task, addition))


def stored_key(task: Task, unit: spec.Unit) -> str:
    """The key the task's labels use for a unit: its own, or the stored unit with the same tests.

    Labels judged before units named the data files their tests read (black-at-merge, spec-v2)
    have shorter keys for the same tests.
    """
    assert task.spec is not None
    keys = [u["key"] for u in task.spec["units"]]
    if unit.key in keys:
        return unit.key
    same = [u["key"] for u in task.spec["units"] if sorted(u["tests"]) == sorted(unit.tests)]
    if len(same) != 1:
        raise ValueError(f"#{task.number}: no stored label for {unit.key}")
    return same[0]


def unit_reason(task: Task, unit_key: str) -> str:
    """The reviewed reason for a unit's label: the review's note where it overrode or settled, then the judge's."""
    assert task.spec is not None
    judged = next(u for u in task.spec["units"] if u["key"] == unit_key)
    override = ((task.spec.get("review") or {}).get("overrides") or {}).get(unit_key)
    parts = []
    if override and override.get("note"):
        parts.append(f"Review: {override['note']}")
    parts.append(f"Judge's reason: {judged['reason']}")
    if judged.get("behaviors_not_in_issue"):
        listed = "\n".join(f"- {b}" for b in judged["behaviors_not_in_issue"])
        parts.append(f"Judge's list of behaviors the issue leaves open:\n{listed}")
    return "\n".join(parts)


def writer_prompt(target: Target, task: Task) -> str:
    failures = evidence.failures_at_base(target, task)
    out = [f"<issue>\n{task.statement}\n</issue>"]
    for unit in spec.units_for(target, task):
        key = stored_key(task, unit)
        specified = unit_label(task, key)
        label = "specified" if specified else "not specified"
        out.append(
            f'<hidden_test key="{unit.key}" ids="{", ".join(unit.tests)}" label="{label}">\n'
            f"<code>\n{unit.source}\n</code>\n"
            f"<change_made_by_the_pull_request>\n{unit.change}\n</change_made_by_the_pull_request>\n"
            f"<failure_before_fix>\n{evidence.unit_failure(failures, unit.tests)}\n</failure_before_fix>\n"
            + ("" if specified else f"<why_not_specified>\n{unit_reason(task, key)}\n</why_not_specified>\n")
            + "</hidden_test>"
        )
    return "\n\n".join(out)


def call(
    model: str, system: str, schema: dict, prompt: str, *, task: Task, workspace: Path | None = None, max_turns: int = 1
) -> dict:
    args = [
        "--model", model, "--tools", "", "--no-session-persistence",
        "--system-prompt", system, "--json-schema", json.dumps(schema), "--output-format", "json",
    ]  # fmt: skip
    mounts = None
    if workspace is not None:
        tools = "Read,Grep,Glob"
        args[args.index("--tools") + 1] = tools
        args += ["--allowedTools", tools, "--max-turns", str(max_turns)]
        mounts = {workspace: "/work:ro"}
    proc = run_claude(args, prompt, mounts=mounts, timeout=1200, image=agent_image(task.env))
    try:
        out = json.loads(proc.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{model} returned no JSON for #{task.number}: {proc.stderr[-500:]}") from e
    result = out.get("structured_output")
    if out.get("is_error") or not isinstance(result, dict):
        raise RuntimeError(f"{model} failed for #{task.number}: {str(out.get('result'))[:500]}")
    result["_cost_usd"] = out.get("total_cost_usd")
    return result


def fix_diff(target: Target, task: Task) -> str:
    """The merged fix outside the tests: what the hint check compares the addition against."""
    files = [f for f in task.other_files if f.startswith(target.source_prefix)] or task.other_files
    diff = sh("git", "diff", f"{task.base_head}^", task.base_head, "--", *files, cwd=target.clone).stdout
    return diff[:MAX_FIX_CHARS]


NAME = re.compile(r"^[+-]?\s*(?:async\s+)?(?:def|class)\s+(\w+)")
HUNK = re.compile(r"^@@.*@@\s*(?:async\s+)?(?:def|class)\s+(\w+)")


def fix_names(task: Task, diff: str) -> set[str]:
    """Files the fix changes, and functions or classes it defines or edits."""
    names = set()
    for f in task.other_files:
        names.add(f)
        names.add(f.rsplit("/", 1)[-1])
    for line in diff.splitlines():
        if not line.startswith(("+", "-", "@@")):
            continue
        for pattern in (NAME, HUNK):
            m = pattern.match(line)
            if m:
                names.add(m.group(1))
    return names


def mechanical_flags(names: set[str], addition: str, allowed: str) -> list[str]:
    """Names from the fix that the addition uses but the allowed text (the issue and hidden tests) does not.

    A name counts as used when the addition has it as a whole word, and as allowed when it appears
    anywhere in the allowed text, in any case (`TestSQLite` allows `SQLite`), so that a flag is
    always a name the agent could not have had.
    """
    flags = []
    for name in sorted(names):
        if len(name) < 4:
            continue
        if re.search(rf"(?<![\w.]){re.escape(name)}(?!\w)", addition) and name.lower() not in allowed.lower():
            flags.append(name)
    return flags


def check(target: Target, task: Task, addition: str, diff: str) -> dict[str, Any]:
    judged = spec.judge_units(target, rewritten_task(task, addition))
    units = {u.key: {"specified": label["specified"], "reason": label["reason"]} for u, label in judged}
    allowed = task.statement + "\n".join(u.source for u in spec.units_for(target, task))
    flags = mechanical_flags(fix_names(task, diff), addition, allowed)
    hint_prompt = (
        f"<issue>\n{task.statement}\n</issue>\n\n<addition>\n{addition}\n</addition>\n\n"
        f"<merged_fix>\n{diff}\n</merged_fix>"
    )
    hints = call(HINT_MODEL, HINT_PROMPT, HINT_SCHEMA, hint_prompt, task=task)
    return {
        "units": units,
        "all_specified": all(u["specified"] for u in units.values()),
        "mechanical_flags": flags,
        "hints": hints["hints"],
        "passed": all(u["specified"] for u in units.values()) and not flags and not hints["hints"],
        "hint_cost_usd": hints["_cost_usd"],
    }


def feedback(result: dict[str, Any]) -> str:
    out = ["Your addition did not pass the checks. Revise it and return the whole addition again."]
    for key, u in result["units"].items():
        if not u["specified"]:
            out.append(f"- A reviewer reading the rewritten issue still finds {key} not specified: {u['reason']}")
    for name in result["mechanical_flags"]:
        out.append(
            f"- The addition names `{name}`, part of the code the fix changes, which neither the issue nor the "
            "tests name. Describe the behavior instead."
        )
    for h in result["hints"]:
        out.append(
            f"- This tells the agent how or where to change the code: {h['text']!r} ({h['why']}). "
            "State only the behavior."
        )
    return "\n".join(out)


def rewrite_task(target: Target, task: Task) -> dict[str, Any]:
    assert task.spec is not None, f"#{task.number} has no task statement check"
    workspace = target.workspace(task.number)
    base_prompt = writer_prompt(target, task)
    diff = fix_diff(target, task)
    attempts = []
    prompt = base_prompt
    for attempt in (1, 2):
        written = call(
            WRITER_MODEL,
            WRITER_PROMPT,
            WRITER_SCHEMA,
            prompt,
            task=task,
            workspace=workspace,
            max_turns=WRITER_MAX_TURNS,
        )
        entry: dict[str, Any] = {
            "attempt": attempt,
            "addition": written["addition"],
            "units_addressed": written["units_addressed"],
            "cannot_specify": written["cannot_specify"],
            "writer_cost_usd": written["_cost_usd"],
        }
        attempts.append(entry)
        if written["cannot_specify"]:
            break
        entry["check"] = check(target, task, written["addition"], diff)
        if entry["check"]["passed"]:
            break
        prompt = (
            f"{base_prompt}\n\n<your_previous_addition>\n{written['addition']}\n</your_previous_addition>\n\n"
            f"<problems>\n{feedback(entry['check'])}\n</problems>"
        )
    final = attempts[-1]
    passed = bool(final.get("check", {}).get("passed"))
    result = {
        "task": task.number,
        "version": VERSION,
        "writer_model": WRITER_MODEL,
        "hint_model": HINT_MODEL,
        "judge": f"{spec.JUDGE_MODEL} {spec.PROMPT_VERSION}",
        "written_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "original_statement_sha": sha(task.statement),
        "passed": passed,
        "excluded_reason": None if passed else ("cannot_specify" if final["cannot_specify"] else "checks_failed"),
        "addition": final["addition"],
        "issue_body": rewritten_body(task, final["addition"]) if passed else None,
        "attempts": attempts,
    }
    if passed:
        result["statement_sha"] = sha(rewritten_task(task, final["addition"]).statement)
    write_json(path(target, task.number), result)
    return result


def load_rewrite(target: Target, task: Task) -> Task:
    """The task with its rewritten issue, for a trial; refuses a rewrite that failed its checks."""
    data = json.loads(path(target, task.number).read_text())
    if not data["passed"]:
        raise ValueError(f"#{task.number}: the {VERSION} rewrite failed its checks")
    if data["original_statement_sha"] != sha(task.statement):
        raise ValueError(f"#{task.number}: the issue changed after it was rewritten")
    return replace(task, issue_body=data["issue_body"])
