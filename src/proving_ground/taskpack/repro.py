"""Does the issue's own example still show the bug on the task's starting code?

Reversing a pull request onto today's code can make its issue stale: later changes may
already have fixed the example the issue gives, and an agent handed that issue gets a bug
report it cannot reproduce. This runs each code block in the issue with the pre-fix tree
(the task workspace) and with the commit the task starts from. The example shows the bug
when some block behaves differently. It does not check which behavior is right. The two
trees differ only by the pull request, so any difference comes from the fix.

Each target has its own probe:
- black: a block that imports black runs as a script; any other Python block is formatted
  twice, under the black options the issue mentions, with and without the preview and
  unstable styles (`black_probe.py`).
- sqlglot: a Python block runs as an interactive session; a SQL block is parsed and
  written in each dialect the issue names, and optimized (`sqlglot_probe.py`).

Bugs that need files, a configuration or a server to show cannot be checked from a code
block, so no_difference means only that no checked block differs. The result is a signal
for review, not a gate.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.config import Target
from proving_ground.env import test_image
from proving_ground.taskpack.model import Task

FENCE = re.compile(r"^```[ \t]*([\w+-]*)[^\n]*\n(.*?)^```", re.M | re.S)
PYTHON_FENCES = {"", "py", "python", "python3"}
REPEATABLE = {"--target-version", "--enable-unstable-feature", "--line-ranges"}
FLAG_PATTERNS = (
    (re.compile(r"(?<![\w-])(--preview|--unstable|--pyi|-S|-C|--skip-string-normalization"
                r"|--skip-magic-trailing-comment|--skip-source-first-line)(?![\w-])"), None),
    (re.compile(r"(?:--line-length|-l)[ =](\d+)"), "--line-length"),
    (re.compile(r"(?:--target-version|-t)[ =](py3\d+)"), "--target-version"),
    (re.compile(r"--enable-unstable-feature[ =]([\w_]+)"), "--enable-unstable-feature"),
    (re.compile(r"--line-ranges[ =]['\"]?(\d+-\d+)"), "--line-ranges"),
    (re.compile(r"^line[-_]length\s*=\s*(\d+)", re.M), "--line-length"),
)  # fmt: skip
IMPORTS_BLACK = re.compile(r"^\s*(?:import|from)\s+black", re.M)


def snippets(body: str) -> list[tuple[str, str]]:
    """(kind, code) for each Python code block that is black's input ("format") or a
    script that calls black ("script"); commands, tracebacks and diffs are skipped."""
    out = []
    for lang, code in FENCE.findall(body.replace("\r\n", "\n")):
        stripped = code.lstrip()
        if lang.lower() not in PYTHON_FENCES or not stripped:
            continue
        if stripped.startswith(("$", ">>>", "Traceback", "error:", "@@", "--- ", "+++ ")):
            continue
        source = textwrap.dedent(code)
        out.append(("script" if IMPORTS_BLACK.search(source) else "format", source))
    return out


def issue_flags(text: str) -> list[str]:
    flags: list[str] = []
    seen: set[tuple[str, ...]] = set()
    for pattern, name in FLAG_PATTERNS:
        for match in pattern.findall(text):
            new = (match,) if name is None else (name, match)
            if new in seen or (new[0] in flags and new[0] not in REPEATABLE):
                continue
            seen.add(new)
            flags += new
    return flags


def variants(base: list[str]) -> list[list[str]]:
    """The issue's options, then with the preview and the unstable style, each also with
    --fast: black's safety check parses with the image's Python, so code for a newer
    target version only formats with the check off."""
    styles = [base] + [[*base, extra] for extra in ("--preview", "--unstable") if extra not in base]
    return [v for style in styles for v in (style, [*style, "--fast"])]


def outcome_key(result: dict[str, Any]) -> tuple[Any, ...]:
    """What must match for two runs to count as the same. Numbers in messages (line,
    column, addresses) are ignored, so only the kind of message counts."""

    def norm(text: str) -> str:
        return re.sub(r"\d+", "#", re.sub(r"0x[0-9a-f]+", "0x", text))

    return (result["exit"], result["out"], result.get("second_out"), norm(result.get("err", "")))


def run_probe(target: Target, task: Task, jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    folder = target.runs() / "probe" / f"pr-{task.number}"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    (folder / "jobs.json").write_text(json.dumps(jobs))
    main_src = main_tree(target, task.base_head)
    script = PROBES[target.probe].script
    cmd = [
        "nice", "-n", "10", "docker", "run", "--rm", "--network", "none", "--memory", "2g", "--pids-limit", "256",
        "-v", f"{target.workspace(task.number)}:/pre:ro", "-v", f"{main_src}:/post:ro",
        "-v", f"{folder}:/probe", "-v", f"{script}:/probe-script/{script.name}:ro",
        test_image(target, task.env), "python", f"/probe-script/{script.name}",
    ]  # fmt: skip
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
    return json.loads((folder / "results.json").read_text())


def main_tree(target: Target, head: str) -> Path:
    """The source at the commit the task starts from (main, or the merge commit), exported once."""
    tree = target.runs() / "probe" / f"main-{head[:12]}"
    source = target.source_prefix.rstrip("/")
    if not (tree / source).exists():
        tree.mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(["git", "archive", head, source], cwd=target.clone, capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)
    return tree


def black_jobs(target: Target, task: Task) -> tuple[int, list[dict[str, Any]], dict[str, Any]]:
    blocks = snippets(task.issue_body)
    base = issue_flags(f"{task.issue_title}\n{task.issue_body}")
    jobs: list[dict[str, Any]] = []
    for i, (kind, code) in enumerate(blocks, 1):
        if kind == "script":
            jobs.append({"id": f"block{i} script", "kind": kind, "code": code})
            continue
        for flags in variants(base):
            jobs.append({"id": " ".join([f"block{i}", *flags]), "kind": kind, "code": code, "flags": flags})
    return len(blocks), jobs, {"scripts": sum(kind == "script" for kind, _ in blocks), "flags": base}


# sqlglot's issue template names two dialects as examples; they say nothing about the issue.
SQLGLOT_TEMPLATE = ('parse_one(sql, read="spark")', 'ast.sql(dialect="duckdb")')
DIALECT_ALIASES = {"postgresql": "postgres", "mssql": "tsql", "sql server": "tsql", "t-sql": "tsql"}
MAX_DIALECTS = 4
SQL_FENCES = {"sql", "mysql", "postgresql", "tsql", "plsql"}


def sqlglot_blocks(body: str) -> list[tuple[str, str]]:
    """(kind, code) for each Python block ("script") and SQL block ("sql") in an issue.
    A block of `>>>` lines keeps only its input lines; output and tracebacks are skipped.
    An unlabeled block is Python if it parses as Python, otherwise SQL."""
    out = []
    for label, code in FENCE.findall(body.replace("\r\n", "\n")):
        lang = label.lower()
        source = textwrap.dedent(code)
        stripped = source.lstrip()
        if not stripped or stripped.startswith(("Traceback", "$", "@@", "--- ", "+++ ")):
            continue
        if stripped.startswith(">>>"):
            lines = [line[4:] for line in source.splitlines() if line.startswith((">>> ", "... "))]
            source = "\n".join(lines) + "\n"
        if lang in SQL_FENCES:
            out.append(("sql", source))
        elif lang in PYTHON_FENCES and parses(source):
            out.append(("script", source))
        elif lang == "":
            out.append(("sql", source))
    return out


def parses(source: str) -> bool:
    try:
        ast.parse(source)
    except SyntaxError:
        return False
    return True


def issue_dialects(text: str, known: list[str]) -> list[str]:
    """The dialects an issue names, in order of first mention, at most MAX_DIALECTS."""
    for example in SQLGLOT_TEMPLATE:
        text = text.replace(example, "")
    lowered = text.lower()
    found: dict[str, int] = {}
    for name in known:
        match = mention(name, lowered)
        if match:
            found[name] = match.start()
    for alias, name in DIALECT_ALIASES.items():
        match = mention(alias, lowered)
        if match and name in known:
            found[name] = min(found.get(name, match.start()), match.start())
    return sorted(found, key=found.__getitem__)[:MAX_DIALECTS]


def mention(name: str, text: str) -> re.Match[str] | None:
    """A word, not part of a path, a file name or a longer identifier (sqlglot/dialects/spark.py)."""
    return re.search(rf"(?<![\w/.-]){re.escape(name)}(?![\w/-]|\.\w)", text)


def sqlglot_dialects(target: Target, head: str) -> list[str]:
    """The dialect modules at a commit: sqlglot/dialects/<name>.py."""
    listing = subprocess.run(
        ["git", "ls-tree", "--name-only", head, "sqlglot/dialects/"],
        cwd=target.clone, capture_output=True, text=True, check=True,
    )  # fmt: skip
    names = [Path(line).stem for line in listing.stdout.split()]
    return sorted(n for n in names if n not in {"__init__", "dialect"})


def sqlglot_jobs(target: Target, task: Task) -> tuple[int, list[dict[str, Any]], dict[str, Any]]:
    blocks = sqlglot_blocks(task.issue_body)
    dialects = issue_dialects(f"{task.issue_title}\n{task.issue_body}", sqlglot_dialects(target, task.base_head))
    jobs: list[dict[str, Any]] = []
    for i, (kind, code) in enumerate(blocks, 1):
        if kind == "script":
            jobs.append({"id": f"block{i} script", "kind": kind, "code": code})
        else:
            # The default dialect too: an issue may name no dialect, or mean sqlglot's own.
            jobs.append({"id": f"block{i} sql", "kind": kind, "code": code, "dialects": ["", *dialects]})
    return len(blocks), jobs, {"scripts": sum(kind == "script" for kind, _ in blocks), "dialects": dialects}


@dataclass(frozen=True)
class Probe:
    script: Path
    jobs: Callable[[Target, Task], tuple[int, list[dict[str, Any]], dict[str, Any]]]


PROBES = {
    "black": Probe(Path(__file__).with_name("black_probe.py"), black_jobs),
    "sqlglot": Probe(Path(__file__).with_name("sqlglot_probe.py"), sqlglot_jobs),
}


def check_issue(target: Target, task: Task) -> dict[str, Any]:
    count, jobs, detail = PROBES[target.probe].jobs(target, task)
    results = run_probe(target, task, jobs) if jobs else []
    showing = [r["id"] for r in results if outcome_key(r["/pre"]) != outcome_key(r["/post"])]
    verdict = "no_snippet" if not count else ("shows_bug" if showing else "no_difference")
    return {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snippets": count,
        **detail,
        "jobs": len(jobs),
        "showing_bug": showing,
        "verdict": verdict,
    }
