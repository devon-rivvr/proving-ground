from proving_ground.taskpack.repro import (
    issue_dialects,
    issue_flags,
    outcome_key,
    snippets,
    sqlglot_blocks,
    variants,
)


def test_snippets_keep_python_input_and_skip_commands_tracebacks_and_diffs() -> None:
    body = (
        "Input:\r\n```python\r\nx = (1)\r\n```\r\n"
        "```\nprint( 1 )\n```\n"
        "```console\n$ black x.py\n```\n"
        "```\n$ black --preview x.py\n```\n"
        "```py\nTraceback (most recent call last):\n```\n"
        "```diff\n-x\n+y\n```\n"
        "```toml\n[tool.black]\n```\n"
    )
    assert snippets(body) == [("format", "x = (1)\n"), ("format", "print( 1 )\n")]
    assert snippets("```python\n    return (\n        x\n    )\n```") == [("format", "return (\n    x\n)\n")]
    assert snippets("```python\nimport black\nblack.format_str('x')\n```") == [
        ("script", "import black\nblack.format_str('x')\n")
    ]


def test_issue_flags_from_text_and_config() -> None:
    text = "I ran `black --preview -l 100 -t py312 x.py` with\n```toml\nline-length = 100\n```\nCtrl-C stops it."
    assert issue_flags(text) == ["--preview", "--line-length", "100", "--target-version", "py312"]
    unstable = "black --enable-unstable-feature hug_parens --enable-unstable-feature=x -S"
    assert issue_flags(unstable) == ["-S", "--enable-unstable-feature", "hug_parens", "--enable-unstable-feature", "x"]


def test_issue_flags_repeat_target_versions_and_line_ranges() -> None:
    text = "with `-t py310 -t py311 -t py310` and `black --line-ranges=1-1 x.py` and `--line-ranges 3-4`"
    assert issue_flags(text) == [
        "--target-version", "py310", "--target-version", "py311", "--line-ranges", "1-1", "--line-ranges", "3-4",
    ]  # fmt: skip


def test_variants_add_preview_and_unstable_once() -> None:
    assert variants([]) == [
        [],
        ["--fast"],
        ["--preview"],
        ["--preview", "--fast"],
        ["--unstable"],
        ["--unstable", "--fast"],
    ]
    assert variants(["--preview"])[2:] == [["--preview", "--unstable"], ["--preview", "--unstable", "--fast"]]


def test_outcome_key_ignores_positions_in_errors_only() -> None:
    a = {"exit": 123, "out": "", "err": "error: cannot format -: Cannot parse: 3:4: x"}
    b = {"exit": 123, "out": "", "err": "error: cannot format -: Cannot parse: 5:1: x"}
    assert outcome_key(a) == outcome_key(b)
    assert outcome_key({"exit": 0, "out": "x = 1\n", "error": ""}) != outcome_key(
        {"exit": 0, "out": "x=1\n", "error": ""}
    )


DIALECTS = ["bigquery", "clickhouse", "duckdb", "postgres", "spark", "spark2", "tsql"]


def test_sqlglot_blocks_sort_python_sessions_from_sql() -> None:
    body = (
        '```python\r\nsqlglot.parse_one("SELECT 1", dialect="clickhouse").sql()\r\n```\r\n'
        "Returns this:\n```sql\nSELECT file AS _t0\n```\n"
        "```\nSELECT a FROM b\n```\n"
        "```python\n>>> import sqlglot\n>>> sqlglot.transpile(\n...     'x')\n['x']\n```\n"
        "```python\nTraceback (most recent call last):\n```\n"
        "```python\nnot python at all (\n```\n"
    )
    assert sqlglot_blocks(body) == [
        ("script", 'sqlglot.parse_one("SELECT 1", dialect="clickhouse").sql()\n'),
        ("sql", "SELECT file AS _t0\n"),
        ("sql", "SELECT a FROM b\n"),
        ("script", "import sqlglot\nsqlglot.transpile(\n    'x')\n"),
    ]


def test_issue_dialects_skip_the_template_examples_and_read_aliases() -> None:
    text = (
        '- Make sure you specify the "read" dialect eg. `parse_one(sql, read="spark")` Clickhouse\n'
        '- Make sure you specify the "write" dialect eg. `ast.sql(dialect="duckdb")` ClickHouse\n'
        "Same on PostgreSQL and SQL Server, but not Spark2."
    )
    assert issue_dialects(text, DIALECTS) == ["clickhouse", "postgres", "tsql", "spark2"]
    assert issue_dialects("spark-submit runs it", DIALECTS) == []
    assert issue_dialects("see sqlglot/generators/bigquery.py and duckdb.parse, in DuckDB.", DIALECTS) == ["duckdb"]
