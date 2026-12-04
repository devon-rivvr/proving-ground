# Scouting a second target repository

## Question

Every task so far comes from one repository, black.
A second repository would show whether the findings carry over.
Which Python projects have enough recent pull requests that could become tasks?

## Method

`scout.py` lists up to 400 pull requests merged since 2026-06-01 in each of 20 Python projects (with `gh`), and counts those that change code and tests and close exactly one issue: the black miner's rule, with "code" and "tests" read loosely from file paths.
It reads public pull request metadata only; nothing was built or run.

## Result (2026-12-04)

| Repository | Merged pull requests listed | Candidates |
| --- | --- | --- |
| tobymao/sqlglot | 400 (the cap) | 189 |
| pylint-dev/pylint | 400 (the cap) | 123 |
| python/mypy | 400 (the cap) | 84 |
| pydantic/pydantic | 400 (the cap) | 47 |
| PyCQA/isort | 134 | 42 |
| pypa/pip | 196 | 35 |
| networkx/networkx | 162 | 19 |
| more-itertools/more-itertools | 78 | 15 |
| pallets/click | 87 | 11 |
| pyparsing/pyparsing | 21 | 7 |
| 9 others (httpx, rich, attrs, pytest, jinja, marshmallow, sphinx, flake8, pip-tools) | | 0 to 2 each |

sympy's listing failed.

## sqlglot, the strongest candidate

- The most candidates by far, and the listing was capped, so there are more.
- Pure Python with no runtime dependencies; an optional compiled extension is not needed for tests.
- Users report dialect bugs as issues, usually with the input SQL and the expected output, which favors fully specified tasks.
  Only maintainers open pull requests, so each task's statement is a user's issue.
- Tests are `unittest` classes under `tests/`, which pytest runs, so the existing grader should work.
  Some tests need the `dev` extra (duckdb, pandas, python-dateutil, pytz).
- It ships its own `CLAUDE.md` and `AGENTS.md`.
  That makes it a natural place to test a popular claim: does the project's own context file help an agent?

Its suite was not timed: running it needs a person's approval (see below).

## What is needed to go further

Building tasks from a new repository means installing its dependencies and running its test suite in Docker, as for black.
That step was not taken, and the choice of repository is Devon's.
