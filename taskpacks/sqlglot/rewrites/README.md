# Rewritten issues (`rewrite-v1`) for e005

The rewrites that e005-rewrite-sqlglot and e005b-rewrite-black give their `rewritten` arm, made by `proving-ground rewrite` (`proving_ground.taskpack.rewrite`) as the [pre-registration](../../../experiments/e005-rewrite-sqlglot/preregistration.md) describes.
This file covers both packs; black's rewrites are in `taskpacks/black-at-merge/rewrites/rewrite-v1/`.
Each `<task>.json` holds the addition, every attempt with its checks, and the hash of the issue it was written for.

## The run (2026-12-05)

| | sqlglot | black-at-merge |
| --- | --- | --- |
| Tasks rewritten | 120 (the sample) | 38 (all eligible) |
| Passed every check | 118 | 35 |
| Passed at the second attempt | 13 | 4 |
| Left out | 2 | 3 |
| Median addition | 1,315 characters | 1,195 characters |
| List-price estimate (writer and hint check) | $31.01 | $5.12 |

- The second attempts came after the hint check flagged a phrase about how to build the output (10 on sqlglot, 4 on black) or the judge still found a unit open (4 on sqlglot); the mechanical name check flagged nothing.
- #5687 and #5748 (black) first stopped with an error: their stored labels predate units that name the data files their tests read, so the units' keys did not match.
  The writer now matches a unit to its stored label by its test ids (`rewrite.stored_key`), and the two were rewritten later the same evening with the same prompt; nothing else changed.
- The pilot's rewrites of sqlglot #8063, #8843 and #9400 are kept here but are not in the sample, so no experiment uses them; #9485, #5241 and #5449 were written again with the rest.

## Left out

Every left-out task was read against its hidden tests and the fix (Claude).
In each, a hidden test pins how the code is built rather than what it does, which the rewrite rules do not allow the addition to state:

- sqlglot #7938: the test checks that `IS NOT NULL` parses to one `exp.Is` node with a `negate` flag, and a case (`IS NOT UNKNOWN`) the second attempt left open.
- sqlglot #9024: the test checks the exact expression class (`exp.ConvertToCharset`) and its argument names.
- black #5513: the test calls a new private helper, `black.concurrency._is_tempdir_too_long_for_unix_sockets()`.
- black #5433: the tests patch `black.pygram.initialize` and `black.cache.CACHE_DIR`, so the code must keep those module attributes; the writer reported it could not say so without describing the code's structure.
- black #5690: the tests need a `blackd` pytest marker and a `blackd_url` fixture, test-harness setup that no issue could describe.

They are left out of both arms, so they do not bias the comparison, but they make the experiment's tasks a little more behavioral than the pool.

## Hand check of 12 passed rewrites

Drawn with `random.Random(20261208).sample` from the 153 passed rewrites of both experiments; each addition was read against every hidden test it addresses and the merged fix.
All 12 state the tests' inputs and expected outputs correctly (every quoted case appears in the tests) and none says where or how to change the code.

| Task | Finding |
| --- | --- |
| black #5408 | GitHub output lines and `Report.write_github_outputs(path)`, which the test calls; correct. |
| black #5427 | The parameter, pragma and unsplittable-string cases with exact output; correct. |
| black #5475 | States the test's bound (fewer than 200 calls to `black.linegen.right_hand_split` for n = 100) and that it is counted by wrapping that module attribute. It names an internal function, which the rules allow because the test patches it, and the issue already names it as the cause. |
| black #5515 | The merge, no-merge and display-width cases with exact output; correct. It also states the `R"hello," R" world!"` case of a test labeled specified, which the rules did not ask for, but the case is in a hidden test and the statement is correct. |
| sqlglot #7934 | Five Trino `WITH FUNCTION` round trips; correct. |
| sqlglot #8486 | Corrects the issue's expected AST (one `Drop` with two columns, not two `Drop` actions), as the test requires; correct. |
| sqlglot #8731 | Corrects the issue's proposed `ADD (...)` to the test's unparenthesized form, with the output per dialect; correct. |
| sqlglot #8990 | Which positions are unnested and which come back unchanged, with exact output; correct. |
| sqlglot #9023 | Step forms that round-trip and the interval output per dialect; correct. |
| sqlglot #9212 | Corrects the issue's `REGEXP_FULL_MATCH` example to the test's `LIKE`, with the cases that must raise; correct. |
| sqlglot #9295 | `TOP(...)` as a function in Snowflake and Oracle, and `top:field`; correct. |
| sqlglot #9484 | `MIN_BY`, the reverse direction, `DISTINCT` and the count form; correct. |

Three of the 12 additions correct the issue's own expected output (#8486, #8731, #9212): there the hidden test asks for something other than what the issue proposed.
The rewritten arm therefore also tells the agent when the issue was wrong, which is part of what "fully specified" means.
