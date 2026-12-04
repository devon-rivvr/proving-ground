"""Run inside the sqlglot test image: run the issue's examples with two sqlglot source trees.

Reads jobs from /probe/jobs.json and writes /probe/results.json with each job's result
under /pre and under /post. A job is either
- {"kind": "script", "code"}: run a Python block as an interactive session would, printing
  the value of each top-level expression and each exception, then going on; or
- {"kind": "sql", "code", "dialects"}: parse a SQL block with each dialect and write it in
  each dialect, then optimize it in each dialect, printing each result or exception.
Both trees are mounted read-only and imported from source.
This file uses only the standard library, because it runs with the image's Python.
"""

import json
import os
import subprocess
from pathlib import Path

TREES = ("/pre", "/post")
TIMEOUT = 60

# Runs a block statement by statement. Snippets often leave out imports, so the common
# ones are made first; an issue's block is usually a session, not a program.
SESSION = r"""
import ast, re, sys

def show(error):
    text = re.sub(r"0x[0-9a-f]+", "0x", f"{type(error).__name__}: {error}")
    print(text[:500])

code = sys.stdin.read()
scope = {"__name__": "__main__"}
exec("import sqlglot\nfrom sqlglot import exp, parse_one, transpile\nfrom sqlglot.optimizer import optimize", scope)
for node in ast.parse(code).body:
    try:
        if isinstance(node, ast.Expr):
            value = eval(compile(ast.Expression(node.value), "<issue>", "eval"), scope)
            if value is not None:
                print(repr(value))
        else:
            exec(compile(ast.Module([node], []), "<issue>", "exec"), scope)
    except BaseException as error:
        show(error)
"""

ROUND_TRIP = r"""
import json, re, sys
import sqlglot
from sqlglot.optimizer import optimize

def show(error):
    return re.sub(r"0x[0-9a-f]+", "0x", f"{type(error).__name__}: {error}")[:500]

sql, dialects = json.loads(sys.stdin.read())
for read in dialects:
    try:
        trees = [t for t in sqlglot.parse(sql, read=read or None) if t is not None]
    except BaseException as error:
        print(f"read {read}: {show(error)}")
        continue
    for write in dialects:
        try:
            print(f"read {read} write {write}: " + ";\n".join(t.sql(dialect=write or None) for t in trees))
        except BaseException as error:
            print(f"read {read} write {write}: {show(error)}")
    try:
        done = [optimize(t.copy(), dialect=read or None).sql(dialect=read or None) for t in trees]
        print(f"optimize {read}: " + ";\n".join(done))
    except BaseException as error:
        print(f"optimize {read}: {show(error)}")
"""


def call(args: list, stdin: str, env: dict) -> dict:
    try:
        proc = subprocess.run(
            args, input=stdin, text=True, capture_output=True, env=env, timeout=TIMEOUT, check=False, cwd="/tmp"
        )
    except subprocess.TimeoutExpired:
        return {"exit": "timeout", "out": "", "err": "timeout"}
    return {"exit": proc.returncode, "out": proc.stdout, "err": proc.stderr[-2000:]}


def run(tree: str, job: dict) -> dict:
    env = os.environ | {"PYTHONPATH": tree, "PYTHONDONTWRITEBYTECODE": "1"}
    if job["kind"] == "script":
        return call(["python", "-c", SESSION], job["code"], env)
    return call(["python", "-c", ROUND_TRIP], json.dumps([job["code"], job["dialects"]]), env)


def main() -> None:
    jobs = json.loads(Path("/probe/jobs.json").read_text())
    results = [{"id": j["id"]} | {t: run(t, j) for t in TREES} for j in jobs]
    Path("/probe/results.json").write_text(json.dumps(results))


if __name__ == "__main__":
    main()
