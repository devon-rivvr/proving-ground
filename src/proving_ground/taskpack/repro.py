"""Does the issue's own example still show the bug on the task's starting code?

Reversing a pull request onto today's code can make its issue stale: later changes may
already have fixed the example the issue gives, and an agent handed that issue gets a bug
report it cannot reproduce. This runs each Python code block in the issue with the
pre-fix tree (the task workspace) and with main. A block that imports black runs as a
script; any other block is formatted twice, under the black options the issue mentions,
with and without the preview and unstable styles. The example shows the bug when some
block behaves differently. It does not check which behavior is right. The two trees
differ only by the pull request, so any difference comes from the fix.

Bugs that need files, a configuration or a server to show cannot be checked from a code
block, so no_difference means only that no checked block differs. The result is a signal
for review, not a gate.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import textwrap
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from proving_ground.config import Target
from proving_ground.env import test_image
from proving_ground.taskpack.model import Task

PROBE = Path(__file__).with_name("black_probe.py")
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
    cmd = [
        "nice", "-n", "10", "docker", "run", "--rm", "--network", "none", "--memory", "2g", "--pids-limit", "256",
        "-v", f"{target.workspace(task.number)}:/pre:ro", "-v", f"{main_src}:/post:ro",
        "-v", f"{folder}:/probe", "-v", f"{PROBE}:/probe-script/black_probe.py:ro",
        test_image(target, task.env), "python", "/probe-script/black_probe.py",
    ]  # fmt: skip
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
    return json.loads((folder / "results.json").read_text())


def main_tree(target: Target, head: str) -> Path:
    """The source at the commit the task starts from (main, or the merge commit), exported once."""
    tree = target.runs() / "probe" / f"main-{head[:12]}"
    if not (tree / "src").exists():
        tree.mkdir(parents=True, exist_ok=True)
        archive = subprocess.run(["git", "archive", head, "src"], cwd=target.clone, capture_output=True, check=True)
        subprocess.run(["tar", "-x", "-C", str(tree)], input=archive.stdout, check=True)
    return tree


def check_issue(target: Target, task: Task) -> dict[str, Any]:
    blocks = snippets(task.issue_body)
    base = issue_flags(f"{task.issue_title}\n{task.issue_body}")
    jobs: list[dict[str, Any]] = []
    for i, (kind, code) in enumerate(blocks, 1):
        if kind == "script":
            jobs.append({"id": f"block{i} script", "kind": kind, "code": code})
            continue
        for flags in variants(base):
            jobs.append({"id": " ".join([f"block{i}", *flags]), "kind": kind, "code": code, "flags": flags})
    results = run_probe(target, task, jobs) if jobs else []
    showing = [r["id"] for r in results if outcome_key(r["/pre"]) != outcome_key(r["/post"])]
    verdict = "no_snippet" if not blocks else ("shows_bug" if showing else "no_difference")
    return {
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snippets": len(blocks),
        "scripts": sum(kind == "script" for kind, _ in blocks),
        "flags": base,
        "jobs": len(jobs),
        "showing_bug": showing,
        "verdict": verdict,
    }
