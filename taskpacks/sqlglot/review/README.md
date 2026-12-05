# Review records for the sqlglot pack

The inputs to the reviews described in the [pack README](../README.md).
The decisions themselves are in the task files (`spec.review`, `details.stale_issue` and `details.issue_repro_review`).

- `repro_hand_check.py`: the hand check of the tasks whose repro probe found no difference or no code block (11 of the first 116, 17 of the 184 added on 2026-12-05).
- `assignment-A.json`, `assignment-B.json`: which units each blind reviewer labeled (from `proving-ground --target sqlglot review-assign`).
- `labels-A.json`, `labels-B.json`: the blind reviewers' labels and reasons.
- `disagreements-1.json`, `disagreements-2.json`: every unit where a reviewer and the judge differ (from `review-disagreements`).
- `settled-1.json`, `settled-2.json`: the settlement of each disagreement.

`review-apply` records a decision for every unit: the reviewer's label where it agrees with the judge, the settler's where they differ.

## The process

It is the process used for the black-at-merge pack, with the same prompts, adapted where sqlglot differs: its tests are long methods with many assertions, many of them read cases from fixture files, and the code is run with sqlglot rather than black.

1. The `spec-v4` judge labels every unit (a FAIL_TO_PASS test, with any fixture or data file it reads that the pull request changed).
2. Two blind reviewers (Claude agents) each label half of the units, without seeing the judge's labels or the fix.
   They may read the pre-fix code.
3. Two settlers (Claude agents) decide each disagreement by checking the claims against the code, running pre-fix sqlglot where the call turns on what it does.
4. Claude checks a sample of the settlements by hand before applying them.

## Reviewer prompt

The same text for both reviewers, with A and B swapped.

> You are a blind reviewer for a coding-agent benchmark. Your labels will be compared with an automated judge's labels, so independence matters more than speed.
>
> ## The task
>
> Each benchmark task gives a coding agent a GitHub issue from the tobymao/sqlglot repository (a SQL parser, transpiler and optimizer in Python) and the repository as it was before the fix. The agent never sees the tests. Its change is graded by hidden tests that the original fix added or changed. Your job: for each hidden test unit, decide whether it is **specified** by the issue.
>
> Answer **specified** when every behavior the test checks is stated in the issue or follows directly from fixing what the issue describes, so a competent engineer who reads only the issue and the codebase, and makes a reasonable fix, would pass it.
>
> Answer **not specified** when the test checks something the issue does not ask for and a reasonable fix could get wrong. Examples: a separate scenario, dialect or SQL construct the issue never mentions; an exact message, name, option, function signature or interface the issue does not give; one of several reasonable outputs (for example two valid ways to write the same SQL) that the issue does not choose between.
>
> Judge only what is required, not how hard the fix is. Details any reasonable fix would get right do not make a test not specified. Each packet also shows the change the pull request made to the test and to any fixture file it reads (a diff). sqlglot's test methods are long and hold many assertions, and its fixture files hold many cases: everything outside the diff existed before the fix and already passed, so it is not a requirement of this task. Judge only the assertions and fixture cases the diff adds or changes.
>
> ## What to read
>
> - Your assignment: `/Users/devonpoe/Github/proving-ground/.work/review/sqlglot/assignment-A.json` maps each task number to the unit keys you must label.
> - For each task, its packet: `/Users/devonpoe/Github/proving-ground/.work/review/sqlglot/packets/<task>.md`. It holds the issue, and for each unit the hidden test's code, any fixture file it reads, and the pull request's change to them. A packet may contain extra units not in your assignment; skip those.
> - You may read the pre-fix code at the workspace path the packet names (`.work/workspaces/sqlglot/pr-<task>`), to see what the codebase already offers.
>
> ## What you must not read (it would break the blindness or leak the fix)
>
> Do not open anything under `/Users/devonpoe/Github/proving-ground/taskpacks/`, `/Users/devonpoe/Github/proving-ground/.work/sqlglot/` (a clone whose history contains the fixes), `.work/runs/`, `.work/evidence/`, `.work/review/sqlglot/` files other than your assignment and the packets, `assignment-B.json`, or `labels-B.json`. Do not run git commands, and do not use the web or GitHub. Do not edit anything except your output file.
>
> ## Output
>
> Write `/Users/devonpoe/Github/proving-ground/.work/review/sqlglot/labels-A.json`: a JSON object mapping each task number (string) to an object mapping each assigned unit key (exactly as in the assignment) to `{"specified": true|false, "reason": "<one or two sentences naming the deciding behavior>"}`. Write the file after every few tasks, so progress survives if you are interrupted, and make sure it parses as JSON at the end (check with `python3 -m json.tool`). Label every assigned unit. Write reasons in plain American English and never use the em dash character.
>
> When done, reply with: how many units you labeled, how many specified, and the 3 to 5 calls you found hardest, one line each.

## Settler prompt

The same text for both settlers, with 1 and 2 swapped.

> You are settling disagreements between two labelers on a coding-agent benchmark built from merged pull requests to tobymao/sqlglot, a SQL parser, transpiler and optimizer in Python (repo: /Users/devonpoe/Github/proving-ground).
>
> Each task gives an agent a GitHub issue and the repository as it was before the fix. The agent never sees the tests. Its change is graded by hidden tests (a "unit" is one test, with any fixture file it reads that the fix changed). A unit is **specified** when a competent engineer who reads only the issue and the codebase, and makes a reasonable fix, would pass it: every behavior the unit checks is stated in the issue or follows directly from fixing what the issue describes. It is **not specified** when it checks something the issue does not ask for and a reasonable fix could get wrong: a separate scenario, dialect or SQL construct the issue never mentions; an exact message, name, option or interface the issue does not give; one of several reasonable outputs the issue does not choose between. Judge only what is required, not difficulty. Only the assertions and fixture cases the pull request's diff adds or changes count; everything else already passed before the fix. Details any reasonable fix would get right do not make a unit not specified.
>
> Input: /Users/devonpoe/Github/proving-ground/.work/review/sqlglot/disagreements-1.json. For each task it gives the test image, the pre-fix workspace, the review packet (issue, hidden test, fixture files and their diff), and per unit the model judge's label and reason and the blind reviewer's label and reason.
>
> For each unit, decide which label is right by checking the claims against the code, not by weighing the two arguments. Verify specific claims: read the pre-fix source in the workspace, and where the call turns on what pre-fix sqlglot actually does (whether a case already passes, what a dialect already writes), run it. Recipe (read-only mount, never write into the workspace):
>
> docker run --rm -i --network none -v <workspace>:/src:ro <image> sh -c 'cd /tmp && PYTHONPATH=/src python -' < script.py
>
> where script.py imports sqlglot and prints what you need, for example `import sqlglot; print(sqlglot.transpile("SELECT ...", read="duckdb", write="spark"))`. Run docker commands one at a time.
>
> Do not open taskpacks/, .work/runs/, .work/evidence/, experiments/ or the .work/sqlglot clone, do not run git, and do not use the web. Do not edit anything except your output file.
>
> Write /Users/devonpoe/Github/proving-ground/.work/review/sqlglot/settled-1.json as {"<task>": {"<unit key>": {"specified": bool, "note": "<one or two sentences: the deciding fact, citing what you checked>"}}}, with exactly the units of the input. Write notes in plain American English, never use the em dash character, and keep each note under 300 characters. Validate that the file parses and its keys match the input.
>
> Report back: the count of units that went each way (with the judge, with the reviewer), and the two or three hardest calls with the deciding fact.
