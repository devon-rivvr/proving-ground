import json
import subprocess

repos = [
    "tobymao/sqlglot",
    "pydantic/pydantic",
    "encode/httpx",
    "Textualize/rich",
    "python-attrs/attrs",
    "PyCQA/isort",
    "pylint-dev/pylint",
    "pytest-dev/pytest",
    "pallets/click",
    "pallets/jinja",
    "marshmallow-code/marshmallow",
    "sphinx-doc/sphinx",
    "networkx/networkx",
    "more-itertools/more-itertools",
    "pyparsing/pyparsing",
    "PyCQA/flake8",
    "jazzband/pip-tools",
    "python/mypy",
    "sympy/sympy",
    "pypa/pip",
]
for repo in repos:
    try:
        out = subprocess.run(
            [
                "gh",
                "pr",
                "list",
                "-R",
                repo,
                "--state",
                "merged",
                "--search",
                "merged:>=2026-06-01",
                "--limit",
                "400",
                "--json",
                "number,files,closingIssuesReferences",
            ],
            capture_output=True,
            text=True,
            timeout=300,
            check=False,
        )
        prs = json.loads(out.stdout)
    except Exception as e:
        print(repo, "ERROR", e)
        continue
    n = 0
    for pr in prs:
        paths = [f["path"] for f in pr["files"]]
        tests = any("test" in p.lower() for p in paths)
        code = any(p.endswith(".py") and "test" not in p.lower() for p in paths)
        if tests and code and len(pr["closingIssuesReferences"]) == 1:
            n += 1
    print(f"{repo:35} merged={len(prs):4} candidates={n}", flush=True)
