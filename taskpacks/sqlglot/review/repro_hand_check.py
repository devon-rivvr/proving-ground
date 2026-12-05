# ruff: noqa: E501 - the jobs keep the issues' SQL examples verbatim
"""Hand check of the sqlglot issues the repro probe could not confirm (2026-12-04, and 2026-12-05 for the expanded pack).

Each job is the issue's own example, corrected only where the issue's snippet does not run
as written (unquoted keys, a SQL line pasted into Python, a typo); it runs on the pre-fix
tree and on the merge commit with the probe's runner. Usage:
    .venv/bin/python taskpacks/sqlglot/review/repro_hand_check.py 7702 7770 ...
The verdicts are in README.md beside this file and in each task's details.issue_repro_review.
"""

import sys

from proving_ground.config import SQLGLOT
from proving_ground.taskpack import repro
from proving_ground.taskpack.model import load_task

JOBS = {
    7702: [
        """from sqlglot.optimizer.normalize import normalize
c = [exp.column(f"c{i}").eq(exp.Literal.string("s")) for i in range(6)]
type(exp.and_(*c[:3]))
len(exp.and_(*c[:3]).args)
tree = exp.or_(exp.and_(*c[:3]), exp.and_(*c[3:]))
normalize(tree.copy()).sql()
normalize(exp.select("*").from_("t").where(exp.or_(exp.and_(*c[:3]), exp.and_(*c[3:]))), dnf=True).sql()
normalize(parse_one("(a AND b) OR BOOLXOR(x, y)", read="snowflake")).sql(dialect="snowflake")"""
    ],
    7770: [
        """sqlglot.parse_one("-- one comment\\n-- another comment\\nSELECT 1;").sql()
sqlglot.parse_one("-- one comment\\n-- another comment\\nSELECT 1;").sql(pretty=True)"""
    ],
    7970: [
        """schema = {"policy": {"id": "INT", "a": "BOOLEAN", "b": "BOOLEAN"}}
sql = "SELECT id FROM policy WHERE (a AND (NOT a OR b)) IS FALSE"
optimize(sql, schema=schema).sql()"""
    ],
    7983: [
        """from sqlglot.executor import execute
tables = {"x": [{"id": 1}, {"id": 2}, {"id": 3}], "y": [{"id": 1}, {"id": 2}]}
execute("SELECT x.id FROM x AS x WHERE EXISTS (SELECT 1 FROM y AS y WHERE NOT (y.id = x.id))", tables=tables).rows
execute("SELECT x.id FROM x AS x WHERE EXISTS (SELECT 1 FROM y AS y WHERE y.id = x.id)", tables=tables).rows"""
    ],
    8463: [
        """parse_one("SELECT r.idx FROM t, UNNEST(t.a) WITH ORDINALITY AS r(v, idx)", read="postgres").sql(dialect="postgres")
parse_one("SELECT r.v, r.idx FROM t, LATERAL UNNEST(t.a) WITH ORDINALITY AS r(v, idx)", read="postgres").sql(dialect="postgres")"""
    ],
    9174: [
        """import sqlite3, duckdb
sql = 'SELECT ROUND(123.45, -1)'
out = sqlglot.transpile(sql, read='sqlite', write='duckdb')[0]
out
sqlite3.connect(':memory:').execute(sql).fetchone()
duckdb.sql(out).fetchone()"""
    ],
    9315: [
        """[sqlglot.parse_one("SELECT top, x FROM t", read=d).sql(dialect=d) for d in ("tsql", "teradata", "redshift")]
sqlglot.parse_one("SELECT top FROM t", read="tsql")"""
    ],
    9319: [
        """sqlglot.transpile("SELECT percentile_cont(cast(0.9 as float)) WITHIN GROUP (ORDER BY x ASC) AS p FROM t", read="postgres", write="duckdb")[0]"""
    ],
    9320: [
        """[sqlglot.transpile("SELECT PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY x DESC) FROM t", read="postgres", write=d)[0] for d in ("databricks", "spark")]
sqlglot.transpile("SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY x DESC) FROM t", read="databricks", write="databricks")[0]"""
    ],
    8709: [
        """from unittest.mock import patch
from sqlglot.tokens import Tokenizer
counts = []
for sql in ("SELECT 1", "INSERT INTO foo (id) VALUES (1)", "UPDATE foo SET id = 3 WHERE id = 7"):
    with patch.object(Tokenizer, "tokenize", autospec=True, side_effect=Tokenizer.tokenize) as tokenize:
        sqlglot.parse_one(sql, read="athena")
        counts.append(tokenize.call_count)
counts"""
    ],
    9328: [
        """optimize(parse_one("select src * 2 as derived, 1 as src from _", read="clickhouse"), dialect="clickhouse").sql(dialect="clickhouse")
from sqlglot.optimizer.qualify import qualify
qualify(parse_one("select src * 2 as derived, 1 as src from _", read="clickhouse"), dialect="clickhouse").sql(dialect="clickhouse")"""
    ],
    # Added 2026-12-05 for the 184 tasks of the expanded pack.
    7735: [
        """[type(sqlglot.parse_one(f"UNDROP {k} x", read="snowflake")).__name__ for k in ("TABLE", "SCHEMA", "DATABASE")]
sqlglot.parse_one("UNDROP TABLE mytable", read="snowflake").sql(dialect="snowflake")"""
    ],
    7835: [
        """[type(e).__name__ for e in sqlglot.parse("EXEC dbo.MyProc @a, @b;", read="tsql") if e]
sqlglot.parse("EXEC @RC = dbo.MyProc @a, @b;", read="tsql")
sqlglot.parse("EXEC @RC = dbo.MyProc;", read="tsql")
sqlglot.parse("EXECUTE @RC = dbo.MyProc @a, @b;", read="tsql")"""
    ],
    7950: [
        """sql = "INSERT INTO TABLE students REPLACE USING (country) SELECT * FROM new_students"
e = sqlglot.parse_one(sql, dialect="databricks")
type(e).__name__
e.sql(dialect="databricks")"""
    ],
    8037: [
        """import duckdb
outs = [sqlglot.transpile(s, read="bigquery", write="duckdb")[0] for s in ("SELECT LAST_DAY(DATE '2008-11-10', WEEK(SUNDAY))", "SELECT LAST_DAY(DATE '2008-11-10', WEEK(MONDAY))")]
outs
[str(duckdb.sql(o).fetchone()[0]) for o in outs]
sqlglot.transpile("SELECT LAST_DAY(DATE '2008-11-10', WEEK(SUNDAY))", read="bigquery", write="duckdb", unsupported_level=sqlglot.ErrorLevel.RAISE)
[sqlglot.transpile(s, read="bigquery", write="duckdb")[0] for s in ("SELECT DATE_TRUNC(DATE '2008-11-10', WEEK)", "SELECT DATE_TRUNC(DATE '2008-11-10', WEEK(SUNDAY))")]"""
    ],
    8246: [
        """from sqlglot import parse, Dialect
from sqlglot.dialects.dialect import NormalizationStrategy
from sqlglot.lineage import lineage
from sqlglot.schema import MappingSchema
sql = "WITH t AS (SELECT p.user_id, gs.n AS to_deposit_days FROM tbl1 p CROSS JOIN (SELECT generate_series AS n FROM TABLE(generate_series(0, 8000))) gs), t2 AS (SELECT t.* FROM t) SELECT user_id, to_deposit_days FROM t2"
dialect = Dialect.get_or_raise("starrocks")
dialect.normalization_strategy = NormalizationStrategy.CASE_INSENSITIVE
expression = parse(sql, read="starrocks")[0]
schema = MappingSchema(dialect=dialect)
schema.add_table("default.tbl1", column_mapping={"user_id": "BIGINT"}, match_depth=False)
lineage(column=None, sql=expression, schema=schema, dialect=dialect, expand_stars=True, validate_qualify_columns=True).name"""
    ],
    8281: [
        """e = sqlglot.parse_one("LOCK TABLE skyeye_container, skyeye_container_milestone, container, container_milestone, shipment_order IN SHARE ROW EXCLUSIVE MODE", read="postgres")
type(e).__name__
e.sql(dialect="postgres")"""
    ],
    8417: [
        """sqlglot.transpile("SELECT DATE_ADD(DATE(dt), INTERVAL HOUR(dt) HOUR) FROM t", read="mysql", write="mysql")[0]"""
    ],
    8486: [
        """e = parse_one("ALTER TABLE FOO DROP COLUMN BAR, BAZ", read="snowflake")
type(e).__name__
e.sql(dialect="snowflake")"""
    ],
    8564: [
        """[sqlglot.transpile(f"SELECT TIMESTAMP '2020-01-01 00:00:00{f}'", read="trino", write="trino")[0] for f in ("", ".1", ".12", ".123", ".1234")]
from sqlglot.optimizer.annotate_types import annotate_types
[annotate_types(parse_one(f"SELECT TIMESTAMP '2020-01-01 00:00:00{f}'", read="trino"), dialect="trino").selects[0].type.sql("trino") for f in ("", ".123", ".1234")]"""
    ],
    8642: [
        """from sqlglot.optimizer.qualify import qualify
sql = "select a.id from `p`.`d`.`t` as a where _partitiontime >= timestamp('2026-01-01')"
schema = {"d": {"t": {"id": "INTEGER", "ts": "TIMESTAMP"}}}
qualify(sqlglot.parse_one(sql, dialect="bigquery"), schema=schema, dialect="bigquery", validate_qualify_columns=False, allow_partial_qualification=True).sql(dialect="bigquery")""",
        """from unittest.mock import patch
from sqlglot.optimizer.qualify import qualify
from sqlglot.optimizer.annotate_types import TypeAnnotator
from sqlglot.schema import MappingSchema
schema = MappingSchema({"d": {"t": {"id": "INTEGER", "ts": "TIMESTAMP"}}}, dialect="bigquery")
tree = sqlglot.parse_one("select a.id from `p`.`d`.`t` as a where _partitiontime >= timestamp('2026-01-01') and a.id in (select id from `p`.`d`.`t` where _partitiontime >= timestamp('2026-01-01'))", dialect="bigquery")
kept = [c for c in tree.find_all(exp.Column) if c.name.lower() == "_partitiontime"]
annotator = TypeAnnotator(schema)
with patch("sqlglot.optimizer.qualify_columns.TypeAnnotator", return_value=annotator):
    q = qualify(tree, schema=schema, dialect="bigquery", validate_qualify_columns=False, allow_partial_qualification=True)
[id(c) in annotator._visited for c in kept]
[c.type is not None for c in kept]""",
    ],
    8778: ["""[sqlglot.transpile("SELECT DAYOFWEEK(d)", read=r, write="bigquery")[0] for r in ("mysql", "spark")]"""],
    9119: [
        """[(d, sqlglot.parse_one("SELECT CHAR(72, 105)", read="sqlite").sql(dialect=d)) for d in ["duckdb", "postgres", "bigquery"]]"""
    ],
    9155: [
        """import sqlite3
out = sqlglot.transpile("SELECT DATE_ADD('2024-01-01 10:00:00', INTERVAL 2 HOUR)", read="mysql", write="sqlite")[0]
out
sqlite3.connect(":memory:").execute(out).fetchone()[0]"""
    ],
    9168: [
        """import sqlite3
out = sqlglot.transpile("SELECT DATE_ADD('2024-01-01', INTERVAL 2 WEEK)", read="mysql", write="sqlite")[0]
out
sqlite3.connect(":memory:").execute(out).fetchone()[0]"""
    ],
    9321: [
        """[(d, sqlglot.transpile("SELECT EXTRACT(ISODOW FROM d) FROM t", read="postgres", write=d)[0]) for d in ("postgres", "duckdb", "spark", "databricks")]"""
    ],
    9325: [
        """[sqlglot.transpile(s, read="postgres", write="spark")[0] for s in ("SELECT STRING_AGG(x, ',') FROM t", "SELECT STRING_AGG(x, ',' ORDER BY y DESC) FROM t")]""",
        """[sqlglot.transpile(s, read="postgres", write="spark, version=3.5")[0] for s in ("SELECT STRING_AGG(x, ',') FROM t", "SELECT STRING_AGG(x, ',' ORDER BY y DESC) FROM t")]""",
    ],
    9374: [
        """[exp.select("c").from_(exp.alias_(exp.to_table("t"), exp.to_identifier(a), table=True)).sql("databricks") for a in ["join", "left", "union", "anti"]]
[exp.select(exp.column(n)).from_("t").sql("databricks") for n in ["null", "true", "false"]]"""
    ],
}

for n in map(int, sys.argv[1:]):
    task = load_task(SQLGLOT, n)
    jobs = [{"id": f"hand{i}", "kind": "script", "code": code} for i, code in enumerate(JOBS[n], 1)]
    for r in repro.run_probe(SQLGLOT, task, jobs):
        same = repro.outcome_key(r["/pre"]) == repro.outcome_key(r["/post"])
        print(f"===== #{n} {r['id']} {'SAME' if same else 'DIFFERS'}")
        for tree in ("/pre", "/post"):
            print(f"  {tree}: {r[tree]['out'].strip()[:700]}")
