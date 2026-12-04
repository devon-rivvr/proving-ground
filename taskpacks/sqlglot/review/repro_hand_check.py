# ruff: noqa: E501 - the jobs keep the issues' SQL examples verbatim
"""Hand check of the sqlglot issues the repro probe could not confirm (2026-12-04).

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
}

for n in map(int, sys.argv[1:]):
    task = load_task(SQLGLOT, n)
    jobs = [{"id": f"hand{i}", "kind": "script", "code": code} for i, code in enumerate(JOBS[n], 1)]
    for r in repro.run_probe(SQLGLOT, task, jobs):
        same = repro.outcome_key(r["/pre"]) == repro.outcome_key(r["/post"])
        print(f"===== #{n} {r['id']} {'SAME' if same else 'DIFFERS'}")
        for tree in ("/pre", "/post"):
            print(f"  {tree}: {r[tree]['out'].strip()[:700]}")
