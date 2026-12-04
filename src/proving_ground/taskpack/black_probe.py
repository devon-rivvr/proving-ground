"""Run inside the black test image: run the issue's examples with two black source trees.

Reads jobs from /probe/jobs.json and writes /probe/results.json with each job's result
under /pre and under /post. A job is either
- {"kind": "format", "code", "flags"}: format the code with black, then format black's
  output again, so a bug that shows only on a second run is seen too; or
- {"kind": "script", "code"}: run the code as a Python script that imports black.
Both trees are mounted read-only; the version file black imports is stubbed outside them.
This file uses only the standard library, because it runs with the image's Python.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path

TREES = ("/pre", "/post")


def call(args: list[str], code: str, env: dict) -> dict:
    try:
        proc = subprocess.run(
            args, input=code, text=True, capture_output=True, env=env, timeout=60, check=False, cwd="/tmp"
        )
    except subprocess.TimeoutExpired:
        return {"exit": "timeout", "out": "", "err": "timeout"}
    return {"exit": proc.returncode, "out": proc.stdout, "err": proc.stderr[-2000:]}


def run(tree: str, stub: str, job: dict) -> dict:
    # Each tree gets its own cache: black caches its compiled grammar under the version,
    # which is the same stub for both, so a shared cache would hide a grammar fix.
    cache = f"/tmp/cache{tree}"
    env = os.environ | {"PYTHONPATH": f"{tree}/src:{stub}", "PYTHONDONTWRITEBYTECODE": "1", "BLACK_CACHE_DIR": cache}
    if job["kind"] == "script":
        return call(["python", "-"], job["code"], env)
    first = call(["python", "-m", "black", *job["flags"], "-"], job["code"], env)
    if first["exit"] != 0:
        return first
    second = call(["python", "-m", "black", *job["flags"], "-"], first["out"], env)
    return first | {"second_out": second["out"], "second_exit": second["exit"]}


def main() -> None:
    jobs = json.loads(Path("/probe/jobs.json").read_text())
    stub = tempfile.mkdtemp()
    Path(stub, "_black_version.py").write_text('version = "0.0.0+probe"\n')
    results = [{"id": j["id"]} | {t: run(t, stub, j) for t in TREES} for j in jobs]
    Path("/probe/results.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
