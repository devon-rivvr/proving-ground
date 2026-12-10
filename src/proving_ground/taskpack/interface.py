"""State the interface (`interface-v1`): what a task's hidden specs use from the code, so a
statement can give the file paths, names and signatures an agent would otherwise guess.

In a codebase whose tests import the files a fix creates, a statement that says only what
to do cannot specify those tests: nothing tells the agent that the new service lives at
`src/lib/services/x.service.ts` and exports `xService.load(client, id)`. Benchmarks for such
code give the agent an interface section; this builds one mechanically, from the TypeScript
compiler, not from a model, so it states exactly what the tests import and nothing of how
the fix works.

For a node target, `extract` runs docker/node/ts-interface.mjs in the task's test image,
with the tree at the merge commit and the agent's starting tree, and stores the result in
the pack under interfaces/<version>/<task>.json. `section` renders the part of it that the
fix adds or changes; what exists unchanged before the fix the agent can read for itself.
Hidden specs that read source files as text are recorded too: no statement can make those
fair, because they check how the code is written.
"""

from __future__ import annotations

import json
import shlex
import shutil
from pathlib import Path
from typing import Any

from proving_ground.config import Target
from proving_ground.env import ensure_images, test_image
from proving_ground.shell import sh
from proving_ground.taskpack.model import Task, write_json

VERSION = "interface-v1"
HEADING = "**The interface the tests use**"
# A signature or type declaration longer than this is named, not pasted: the compiler can
# print a whole generated schema type or an inferred service type, hundreds of thousands
# of characters that would bury the ticket.
MAX_SIGNATURE_CHARS = 10_000
TIMEOUT_SECONDS = 900


def path(target: Target, number: int) -> Path:
    return target.pack / "interfaces" / VERSION / f"{number}.json"


def spec_files(target: Target, task: Task) -> list[str]:
    """The pull request's spec files that hold FAIL_TO_PASS tests."""
    held = {t.split("::", 1)[0] for t in task.fail_to_pass}
    return sorted(f for f in task.test_files if f in held or f.removeprefix(target.tests_prefix) in held)


def extract(target: Target, task: Task) -> dict[str, Any]:
    """Run the extractor for the task and store its result."""
    if target.stack != "node":
        raise ValueError(f"{target.name}: the interface is extracted for node targets only")
    specs = spec_files(target, task)
    if not specs:
        raise ValueError(f"#{task.number} has no spec file with a FAIL_TO_PASS test")
    ensure_images(target, task.env)
    tree = target.work / "trees" / target.name / f"interface-{task.number}"
    if tree.exists():
        sh("git", "worktree", "remove", "--force", tree, cwd=target.clone)
    tree.parent.mkdir(parents=True, exist_ok=True)
    sh("git", "worktree", "add", "--detach", tree, task.merge_sha, cwd=target.clone)
    try:
        script = "ln -sfn /opt/deps/node_modules /repo/node_modules && ts-interface " + shlex.join(specs)
        proc = sh(
            "docker", "run", "--rm", "-w", "/repo",
            "-e", f"FIX_FILES={' '.join(task.other_files)}", "-e", f"TESTS_PREFIX={target.tests_prefix}",
            "-v", f"{tree}:/repo", "-v", f"{target.workspace(task.number)}:/before:ro",
            "--entrypoint", "sh", test_image(target, task.env), "-c", script,
            check=False, timeout=TIMEOUT_SECONDS,
        )  # fmt: skip
    finally:
        sh("git", "worktree", "remove", "--force", tree, cwd=target.clone, check=False)
        shutil.rmtree(tree, ignore_errors=True)
    if proc.returncode != 0:
        raise RuntimeError(f"#{task.number}: the interface extractor failed:\n{proc.stderr[-2000:]}")
    data = json.loads(proc.stdout)
    data |= {"version": VERSION, "task": task.number, "merge_sha": task.merge_sha, "specs": specs}
    write_json(path(target, task.number), data)
    return data


def save_spec(target: Target, number: int, result: dict[str, Any]) -> None:
    """Store the task statement check of the ticket with this interface section."""
    data = load(target, number)
    if data is None:
        raise ValueError(f"#{number} has no interface")
    write_json(path(target, number), data | {"spec": result})


def load(target: Target, number: int) -> dict[str, Any] | None:
    p = path(target, number)
    return json.loads(p.read_text()) if p.exists() else None


def stated(name: dict[str, Any]) -> bool:
    """Whether a name is part of the stated interface: new or changed, or used through
    members that are."""
    return name["status"] != "unchanged" or any(m["status"] != "unchanged" for m in name["members"])


def shown(text: str) -> str:
    if len(text) <= MAX_SIGNATURE_CHARS:
        return text
    return f"<a type of {len(text):,} characters, not shown; read it in the file>"


def section(data: dict[str, Any]) -> str:
    """The interface section of a statement: the files, names and signatures the hidden
    specs use that the fix adds or changes, and the declarations of the types they name.
    Empty when the fix adds or changes nothing the specs use."""
    lines: list[str] = []
    for module in data["modules"]:
        names = [n for n in module["names"] if stated(n)]
        if not names and module["status"] != "new":
            continue
        lines.append(f"- `{module['path']}`" + (" (a new file)" if module["status"] == "new" else ""))
        for name in names:
            label = {"new": "new", "changed": "changed"}.get(name["status"], "existing")
            members = [m for m in name["members"] if m["status"] != "unchanged"]
            if members:
                lines.append(f"  - `{name['name']}` ({label}), with:")
                for m in members:
                    lines.append(f"    - `{m['name']}: {shown(m['signature'])}` ({m['status']})")
            else:
                lines.append(f"  - `{name['name']}: {shown(name.get('signature') or '?')}` ({label})")
    for f in data.get("files", []):
        lines.append(f"- `{f['path']}` (a new file; the tests find it by `{f['named_as']}`)")
    if not lines:
        return ""
    text = [
        HEADING, "",
        "The tests use these from the code. Files and names marked new must be created as given; "
        "the signatures are the ones the tests expect.", "", *lines,
    ]  # fmt: skip
    if data.get("types"):
        text += ["", "Types these use:", "", "```ts"]
        text += [f"// {t['path']}\n{shown(t['declaration'])}" for t in data["types"]]
        text += ["```"]
    return "\n".join(text) + "\n"
