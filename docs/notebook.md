# Lab notebook

The running record of this project: decisions, findings, ideas and what is running.
Details live in the linked write-ups; this page says what happened and why.
New entries are added as they happen, and nothing important is kept only outside the repository.

## Running now

Plan step 5, started 2026-12-08: the harness now runs a node (TypeScript) target, and the private pack's first task is building end to end.
The pack itself, its tasks and its results stay outside this repository; here it is "the private pack", and only the harness changes are public.
As of 2026-12-10: 82 valid tasks, all judged with and without the interface, a blind spot-check of the judge and a list of what the tickets leave out (see Findings). Next is the e006 pre-registration for Devon's approval; work paused that afternoon for the usage limit.

## Plan

The order of work, agreed with Devon on 2026-12-05.
Work follows this list; a change of order or a new step is made with Devon and logged under Decisions with its reason.
Ideas not on this list stay under Ideas until Devon moves them here.

1. **Finish the sqlglot expansion** (done 2026-12-05): judge, repro check and blind review of the 184 new tasks; update the pack README, this notebook and the explainer.
2. **e004, Opus 5.5 against Sonnet 5.5 on sqlglot** (done 2026-12-06): no difference can be called, +3 points (95% interval -1 to +7); see Findings.
3. **While e004 runs: a feasibility spike on a private codebase** (a TypeScript web app), approved by Devon (done 2026-12-05: go on infrastructure, no-go on fairness as tasks are defined today; see Findings).
   It is read-only on that codebase, and its details and results stay out of this repository; here it is recorded only as go or no-go.
   It checks whether merged changes there make valid tasks: tests that fail before the fix and pass after it, in a sealed container, with a linked ticket as the task statement.
4. **Rewrite the issue** (idea 1, done 2026-12-08) on black and sqlglot: the causal test of e002's finding that unclear issues cost about 40 points.
   Approved by Devon on 2026-12-05 as e005 ([pre-registration](../experiments/e005-rewrite-sqlglot/preregistration.md)): Sonnet 5.5 with the issue as written against the issue plus an addition that states what the hidden tests check (`proving-ground rewrite`), on 120 sqlglot tasks and the 38 black ones; a pilot on 6 tasks passed every check.
   Rewrites done 2026-12-05: 118 of 120 sqlglot and 35 of 38 black tasks passed every check, and a hand check of 12 found all correct ([rewrites](../taskpacks/sqlglot/rewrites/README.md)); the five left out have tests that pin how the code is built. Done 2026-12-08: the rewrite took Sonnet 5.5 from 5% to 87% on sqlglot (+82 points, 95% interval +75 to +88) and from 21% to 75% on black (+54, +39 to +69); see Findings.
5. **A private task pack on that codebase, with the interface stated** (idea 9), then the same rewrite experiment on its own tickets.
   The spike said go only with that changed task design, and Devon chose it on 2026-12-05.
   Started 2026-12-08, in four parts: node support in the harness (about a day), building the pack (about a day of machine time), the task statements with the interface stated and their review (about a day), and a pre-registration for Devon to approve before any trial.
6. **A public TypeScript web-app target** (for example Next.js with Postgres), scouted as sqlglot was, so the results cover more than Python libraries.

Later, unordered: the project's own context file (idea 2), effort (idea 4), a realistic checkout (idea 7), and labeling pull-request-added tests (idea 8).

## Decisions

Decisions are Devon's unless marked as Claude's.
Claude makes small calls itself and lists them here for Devon.

### Standing rules

- Experiments are pre-registered: the design, the analysis and the decision rule are committed before the first trial.
- No task label changes after outcomes are seen unless Devon decides it; an experiment is analyzed with the labels it ran with (`labels.json`).
- Agent runs use the unmodified `claude -p` CLI on a subscription token, never an API key.
- Commits use the GitHub noreply address.
- Effort level is stated for every model run.

### Log

- **2026-12-03**: psf/black is the first target repository; tobymao/sqlglot is the second if more tasks are needed.
- **2026-12-04**: Task statement rule: a judge labels each FAIL_TO_PASS test as specified by the issue or not, people review the labels, and tasks with an unspecified test stay in the pack but are reported apart from the headline set.
- **2026-12-04**: Devon accepted every recommendation of the [label check](../taskpacks/black/label-check.md), including a separate `stale_issue` flag.
- **2026-12-04**: Build a second black pack with each task at its pull request's merge commit; keep the first pack frozen, because e001 and e002 ran on it.
- **2026-12-04**: e003 compares Haiku, Sonnet and Opus 5.5, all at medium effort (the CLI's default, as in e001 and e002); approved and started.
- **2026-12-04** (Claude, by a rule fixed in advance): `spec-v4` replaces `spec-v2` as the default judge ([spike](../spikes/judge-v3/README.md)).
- **2026-12-04**: sqlglot becomes the second target, in addition to black, not instead.
- **2026-12-04** (Claude): build a seeded random sample of 120 of sqlglot's 308 candidates first, to keep review manageable; the rest can be added later.
- **2026-12-04** (Claude): flag #5544 and #5646 of black-at-merge as stale after a hand check, extending Devon's stale-issue rule.
- **2026-12-04** (Claude): #7957 of sqlglot stays invalid: main's rewritten copy of its merge commit also adds tests that the pull request on GitHub does not have, so the copy is a different change. #8523 and #8709 built on main's copies, which match their pull requests, and are valid. (Corrected 2026-12-05: main's copies are amended commits with different content, not the same change; see Findings.)
- **2026-12-04** (Claude): build a repro probe for sqlglot (backlog idea 6), so its headline set leaves out stale issues as black's does. A Python block runs as an interactive session; a SQL block is parsed, written and optimized in each dialect the issue names; the pre-fix tree is compared with the merge commit. On the first three tasks it shows the bug for #7717 and #7737 and no difference for #7702, whose example optimizes the same on both trees; no-difference cases get a hand check, as on black.
- **2026-12-04** (Claude): when a sqlglot pull request's merge commit is no longer on main (history was rewritten for 3 of the 120 sampled), build the task at main's copy of that commit, found by the `(#N)` in its subject; the task records GitHub's commit as `details.github_merge_commit`.
- **2026-12-04**: the next experiment repeats e003's one called difference, Opus 5.5 against Sonnet 5.5 at medium effort, on sqlglot (e004).
- **2026-12-04**: before e004 runs, build and review the other 188 sqlglot candidates, so the headline set grows from 49 to about 120 tasks.
  With 49 tasks e004 would detect e003's 12-point difference with a probability of only about 0.56 to 0.75; with about 120, its MDE is about 8 points. The e004 pre-registration is redrafted for the full set and approved by Devon before the first trial.
- **2026-12-05**: the order of work is fixed in the Plan above. While e004 runs, Claude does a read-only feasibility spike on a private codebase, recorded here only as go or no-go.
- **2026-12-05**: Devon approved the e005 pre-registration (rewrite the issue): Sonnet 5.5 only, sqlglot's 120 sampled tasks decide and black's 38 replicate, rewrites written while e004 runs and trials after e004's results.
- **2026-12-05**: the private-codebase spike found that most hidden tests there import files or names the ticket never gives; Devon chose to build that pack with task statements that state the interface the tests use (idea 9), over grading only behavior tests or dropping the pack.
- **2026-12-05**: Devon approved the e004 pre-registration: 126 tasks, 3 trials per task and arm (756), medium effort, and a 7-day stop at 40% (raised from 25%, since the run should use about 20 points of the window), resuming after the window resets.
- **2026-12-08**: the harness runs a private target (Claude, to start Plan step 5). A target can be defined in a local file outside this repository (`~/.config/proving-ground/targets.toml`), with a root folder that holds its pack, work folder and experiments, so nothing of a private codebase reaches this repository; only the generic harness code is public. A target can also be a node project: its environment is the merge commit's npm lockfile and Node version, installed with `npm ci` in one multi-stage image (`docker/node`) whose test and agent stages share the dependency and browser layers, and task statements can come from files instead of GitHub issues.
- **2026-12-10**: the private pack's statements now carry the parent issue (the epic) and the comments written before work started, not only the title and description (Devon asked whether the comments were included; they were not). The factory that does this work in practice reads both, and 72 of the 100 tickets have comments from before the start (287), many of them the refined spec. A comment that is the factory's own work on the ticket is left out, recognized by how it begins: implementation plans and their approvals, risk assessments, build notes and screenshots for the pull request (122 dropped, 165 kept). A plan is a previous agent's answer, not the ticket. The first judge labels, on title and description only, said 4 of 77 tasks were fully specified and 87% of the hidden spec files tested something the ticket did not state (75% with the interface); every task is judged again on the new statements, and the first labels stay in the pack's history.
- **2026-12-08**: Devon raised Docker's memory from 7.75 GB to 14 GB for the private pack's suite, which at 7.75 GB fit only 3 test workers. Its specs start an in-memory Postgres and some a browser, about 2.3 GB per worker at peak, so it runs on 4 workers (Claude): 6 still ran out of memory, and the machine's other work keeps the CPU busy, so more workers made the run slower, not faster.
- **2026-12-08**: a node target is graded in two stages (Claude): first only the spec files that hold the FAIL_TO_PASS tests, and the whole suite only if they all pass. A FAIL_TO_PASS test that fails decides the trial whatever else runs, so the outcome is the one a single full run gives; only the list of other tests broken is skipped for those trials. The build likewise uses the baseline's run as the oracle's when the restored tree is the merge commit, the tree the baseline ran. A full run of that suite takes 8 to 10 minutes, so this halves the build and most grading.
- **2026-12-08**: the private pack's task statements are its tickets as the engineer had them when work started (Claude, with Devon's read-only Linear API key): the description exactly as written and the title as of the start. Linear records that a description was edited, not the old text, so a ticket edited after work started is marked and left for the pre-registration to settle (5 of the 100 sampled), as is one never marked started. Links and images in a ticket stay as written; an agent cannot open them, as an engineer's ticket also points elsewhere.
- **2026-12-08**: "state the interface" is built mechanically, not by a model (Claude): the TypeScript compiler, run in the task's image on the merge commit and on the agent's starting tree, lists what the hidden specs import from the code, keeps what the fix adds or changes (new files, new exports, the methods the specs call on a service, changed signatures, and the new types those signatures name), and the new files a spec names in a string, such as a migration it reads by file name. It states nothing of how the fix works. On the first tasks it states a new module's path and signatures where the fix creates one, and nothing where the specs use only existing code.
- **2026-12-08**: the task statement check for a node target is `spec-ts-v1` (Claude): one unit per hidden spec file, its failure before the fix taken from the build's no-op run (a spec that cannot load gets its load error), and a prompt for tickets that treats an interface section as given and a spec that reads source files as text as not specified. Each task is judged twice, against the ticket and against the ticket with its interface, because that is the comparison the experiment makes.
- **2026-12-08**: a bare `npx` no longer flags a trial as fetching (Claude). In a node project it runs a tool the project installed (`npx tsc`), so the private pack's first trial was flagged three times for nothing; the flag now matches only the forms that install a package (`npx --yes` or `--package`, `pnpm dlx`, `yarn dlx`, `bunx`, `npm install`, `npm ci`, `npm exec`). Run over the 2,001 trials of e003 to e005 it flags exactly the trials the old pattern flagged.
- **2026-12-07**: Devon raised e005's 7-day stop from 40% to 50% during the run, in both experiments' `experiment.json`: at about 1.85 points per 100 trials the window would have reached 40% about 70 trials into black and paused until the 2026-12-08 17:00 UTC reset. The stop guards Devon's own use of the subscription, not the measurement, so no design, metric or analysis changes; the pre-registration keeps its original text and the results notes record the change. The sqlglot process loaded 40% at its start, so if it stops near its end, black starts under 50% and sqlglot is resumed after it.

## Findings

- **Building at the merge commit works.**
  The same 82 black pull requests give 79 valid tasks at their own merge commits, against 28 on today's main ([pack](../taskpacks/black-at-merge/README.md)).
- **Unclear issues cost about 40 points** (e002, black).
  Within the same trials, tests the issue specifies pass about 75 to 83% of the time, and tests it does not specify about 30% ([notes](../experiments/e002-unspecified/results-notes.md)).
  This was a correlation on one repository; e005 tested the cause (next).
- **Stating what the tests check makes unclear tasks solvable** (e005, Sonnet 5.5 at medium effort, the issue as written against the issue plus an addition that states the behavior the hidden tests check; [sqlglot notes](../experiments/e005-rewrite-sqlglot/results-notes.md), [black notes](../experiments/e005b-rewrite-black/results-notes.md)).
  On 118 unclear sqlglot tasks the resolve rate went from 5% to 87%, +82 points (95% interval +75 to +88), and on 35 unclear black tasks from 21% to 75%, +54 points (+39 to +69); no sqlglot task and one black task did worse.
  The gain sits in the tests the issue left open (7% to 94% on sqlglot, 19% to 87% on black), and after the rewrite the unclear tasks resolve at about the rate of the clear ones (sqlglot 87% against e004's 88%; black 75% against e003's 64%, different tasks).
  So most of the gap on unclear tasks is missing information, not harder code. It is an upper bound: the writer saw the hidden tests, which a ticket writer cannot.
  The one task that did worse (black #5686) had a correct addition that framed the fix as "keep the parentheses", which steered two of three agents to a broader change; how an addition is worded can steer the approach even when it states only behavior.
- **Opus 5.5 resolves more black tasks than Sonnet 5.5, by 12 points, and the call is fragile** (e003, 36 headline tasks, all at medium effort: Opus 76%, Sonnet 64%, Haiku 61%; [results](../experiments/e003-three-models/results.md), [notes](../experiments/e003-three-models/results-notes.md)).
  The 97.5% interval is +1 to +24 points, below the planned 21-point MDE; Opus wins 8 tasks and loses 1, and leaving out any one of the 8 puts zero in the interval.
  Its list-price estimate is about 3.6 times Sonnet's.
- **On sqlglot, Opus 5.5 and Sonnet 5.5 cannot be told apart** (e004, 126 headline tasks, 756 trials, medium effort: Opus 91%, Sonnet 88%, +3 points, 95% interval -1 to +7; [results](../experiments/e004-sqlglot-opus-sonnet/results.md), [notes](../experiments/e004-sqlglot-opus-sonnet/results-notes.md)).
  e003's 12-point difference on black does not show here, but the tasks were near the ceiling: both arms resolved every trial of 101 tasks and none of 5, and of the other 20 Opus led on 13 and Sonnet on 6.
  sqlglot's headline tasks are much easier for both models than black's (88 to 91% against 64 to 76%), so the question "is Opus better" now needs harder tasks, such as the not fully specified ones, to answer; the observed spread (sd 0.24) puts a repeat's MDE at about 6 points.
  Opus's list-price estimate was 2.8 times Sonnet's ($0.31 against $0.11 per resolved trial). All 21 trials that fixed the bug but broke another test failed the same way when graded again, and within each of their 5 tasks every one broke the same existing test.
- **Haiku and Sonnet 5.5 still cannot be told apart** on black, now in three experiments (e001: 73% and 67% on 11 tasks; e002: 27% each on 16; e003: 61% and 64% on 36, difference -3 points, 97.5% interval -15 to +9).
  Haiku costs about a fifth of Sonnet's list-price estimate and takes about twice the turns.
- **A third of failures fixed the bug and broke something else** (e003: 39 of 107 failed trials passed every hidden test).
  26 of them had edited the test that then broke, mostly rewriting an existing case's expected output to fit the new behavior; grading restores the tests, so they fail.
  On #5170, every Haiku and Sonnet trial changed black's stable style, while every Opus trial put the change behind `--preview`, as black's contributing guide asks and as the real pull request did.
- **Tests a pull request adds that already pass are never labeled.**
  The task statement check labels FAIL_TO_PASS tests only, but a test the pull request adds that passes before the fix is graded as one that must keep passing, unseen by the agent.
  In e003 such tests alone failed 8 trials on 2 tasks; both were checked by hand and are fair (#5170 follows the contributing guide; #5471 guards behavior the pre-fix code has).
- **Agents work around a missing generated file.**
  black's `src/_black_version.py` is written at install time, and the agent's workspace has none, so 309 of 324 e003 trials wrote a stub before black would import, and one test (`test_schema_entrypoint`) fails for every agent.
  It is the same for every arm and every experiment so far, so it biases no comparison, but it costs turns and teaches agents that a failing test is normal.
- **The task statement judge is right about 4 units in 5**, and wrong in both directions.
  Showing it each test's failure before the fix, and letting it read the code, raised held-out agreement from 73% to 81% ([spike](../spikes/judge-v3/README.md)).
- **What makes an issue specified.**
  The units judged not specified fall into five patterns: an exact message, name or exit code the issue never gives; scenarios the issue never mentions; one of several valid outputs; a new interface the issue does not name; and an example that no longer shows the bug.
  The well specified issues have a concrete before and after example, exact wording for anything user-visible, a stated scope, and say where any approach is fine.
- **The sqlglot pack is complete: 300 valid tasks, 126 in the headline set** ([pack](../taskpacks/sqlglot/README.md)).
  All 308 candidates were built, in two batches (120 on 2026-12-04, 188 on 2026-12-05), and 300 are valid, about the same share as black-at-merge (79 of 82); the second batch added 77 headline tasks to the first's 49.
  Its issues are better reproducible than black's: the repro probe shows the bug for 272 of 300, and a hand check of the other 28 found 1 stale issue (black: 5 of 79) and 2 tasks whose merged change does not fix the issue (below).
- **On sqlglot the judge agrees with the blind review on 90% of units** (487 of 540, kappa 0.80; 181 of 199 in the first batch and 306 of 341 in the second), against 80% (kappa 0.56) for `spec-v2` on black-at-merge.
  On its own it would have let 12 unfair tasks into the headline set of 126 and kept 10 fair ones out.
  The difference mixes the better judge with an easier repository, so it is not a clean comparison.
  Its remaining errors in both directions: it lets in tasks whose issue proposes a fix that fails the hidden test, and keeps out tasks over assertions outside the diff or over claims about the code that a run disproves.
- **Claude Code 2.1.336 runs headless sessions at medium effort** for Haiku, Sonnet and Opus 5.5 when no level is given.
- **Subscription use is small**: 162 trials of Haiku and Sonnet used about 2% of the 7-day window.

- **Two harness faults made good sqlglot tasks look invalid** (found after 43 of 120 builds, 12 of them invalid).
  sqlglot's optimizer tests read their cases from fixture files (`tests/fixtures/optimizer/simplify.sql`), and many fixes add cases there only; the build linked a broken test to the pull request only through test modules the pull request changed, so these tests counted as "other tests broken" and the task had no FAIL_TO_PASS test.
  Separately, the suite ran one worker per core, and the executor's TPC-H and TPC-DS tests ran the Docker VM out of memory, so crashed workers looked like failing tests, in two baselines too.
  Fixed: a test also links through a fixture file named in its function, in any module; the suite runs four workers; images carry a hash of their recipe and an outdated one is rebuilt; the 13 affected candidates and both baselines are rebuilt.
- **Agents try to download the package they are fixing.**
  In e003's first 290 trials, three agents (Opus once, Haiku twice) ran `pip download black==<version>`, presumably to compare with a release; no other trial tried to fetch anything, flagged or not (checked in the full transcripts).
  The egress proxy refused all three. On an open network a release newer than the task's commit can contain the fix itself, so blocking everything but the model API is necessary, not just tidy.
- **A judge unit left out the fixture file its test reads.**
  A unit showed a test with the data file it was parametrized by, but not a file the test names in a string, as sqlglot's `check_file("simplify")` reads `tests/fixtures/optimizer/simplify.sql`.
  On sqlglot 23 tasks were affected, and for many the fixture is the whole change, so the judge saw "(no change)"; found while preparing the blind review, before any experiment used the pack.
  Fixed (`spec.data_files_for`), and the 23 tasks are judged again. The first fix missed 6 of them: it re-parsed the test function on its own, which fails when the function holds a multi-line string starting at column 0, and quietly found no strings; strings now come from the parsed module. After the fix every stored unit matches a fresh computation, checked on all 116 tasks.
  On black it affected 3 tasks: in #5568 and #5687 the same file was shown in a sibling unit of the same packet; in #5748 (`tests/data/invalid_code.toml`, two lines) it was never shown. #5748 is labeled not specified because its test asserts the exact message `Cannot use code in the pyproject.toml file.`, which the issue never gives (it also allows reporting an unknown key instead); the unseen file holds exactly the issue's own example, `code = "x = 1"`, so it could not change the call (checked by hand). Black's labels stay as they are, by the no-relabeling rule; #5748 ran in e002 only.
- **The network flag over-matched, and now matches only fetching commands.**
  It matched any URL, so 20 of the 24 trials it flagged in e001 to e003 had only written a github.com link into a comment or test case, and it stored the first 300 characters of a command, which hid the match in long ones ([hand review](../experiments/e003-three-models/results-notes.md)).
  After e003 ended (Claude), it matches commands that run a fetching tool (curl, wget, git's network commands, pip and uv installs, Python HTTP calls, sockets) and stores the text around the match.
  Run on all 487 attempts of e001 to e003, it flags exactly the 4 that the hand reviews found real (e002's `pip install`, e003's three `pip download`) and nothing else.
  Past experiments keep the flags they recorded; flagged trials are still reviewed by hand.
- **sqlglot's maintainer sometimes amends a merged commit, and the pack README described this wrongly.**
  Six candidates (#7880, #7957, #8285, #8360, #8523, #8709) were merged, then amended and force-pushed to main 4 to 17 minutes later on the same parent, with different content (for #8709 a larger rewrite of the tokenizer's fallback).
  The build has always used main's commit, and the judge's diff and grading come from it too, so each task is consistent; but the README said main's copies of #8523 and #8709 were "the same change", which GitHub's commits disprove (found on 2026-12-05 while checking the two new cases, and corrected).
- **A pull request can break other tests at its own merge commit.**
  sqlglot #8856 broke 4 tests (`test_is_precedence` in three modules and `test_simplify`), which pass at its parent; #8877 fixed them two days later, and #8874 merged in between.
  Grading counts only tests that pass at the task's merge commit, so the 4 are left out of both tasks and no agent is penalized either way.
- **A merged change does not always fix the issue it closes.**
  sqlglot #9374 says it fixes issue #9370 (reserved words left unquoted for Databricks), but its merged commit only adds `CURRENT_PATH` handling, and the issue's bug shows before and after; in #8642 the fix adds cache evictions at other sites than the one the issue names.
  Both were found by the repro hand check on 2026-12-05; their hidden tests check behavior the issue never asks for, so the review should keep them out of the headline set, and the spot checks confirm it.
- **An agent's own test run can run its container out of memory** (e004, 2026-12-06).
  An Opus trial on sqlglot #9066 ran the whole suite with `pytest -n auto`, one worker per core, and the TPC-H and TPC-DS tests ran the Docker VM (7.75 GB) out of memory, as they did while the pack was built; the container was killed (exit 137) and the trial recorded as an infrastructure failure, which the batch retries as pre-registered.
  16 of the first 442 trials used `-n auto` and this was the only one killed; the e004 notes will report every such retry.
- **On a private TypeScript web app, merged changes make valid tasks but rarely fair ones** (feasibility spike, 2026-12-05; details stay private).
  In a random sample of 30 recent merged changes, 27 have tests that fail before the fix and all pass at the merge commit, the tests run offline in seconds, and nearly every change links to one ticket.
  But in about 25 of the 27, the hidden tests import a file the fix creates, call a name it adds, or read the source text, none of which the ticket states, so about 1 or 2 would count as fully specified, against 126 of 300 on sqlglot.
  A pack there needs task statements that give the interface (idea 9).

- **On the private pack, the ticket's comments and epic barely help; the stated interface helps more; refinement shows no gain** (2026-12-10, judge labels on 82 valid tasks, 278 hidden spec files; not yet checked by the blind spot-check).
  On the 79 tasks judged both ways, the share of spec files the ticket does not specify went from 88% with title and description to 84% with the parent epic and the comments made before work started, and from 76% to 68% with the interface section added as well.
  Tickets that had their own refined spec as a comment before work started were no better specified than tickets with none (84% against 88% unspecified, 66% against 75% with the interface); the few written from an epic's refined spec did better (61%, 6 tasks).
  So what the hidden tests check is mostly not in the ticket even after refinement: exact wording, names, error contracts, edge cases and rule choices the refine step does not settle (a grouped list is being made for the refine step).
  The judge is a model; these are its labels until the blind spot-check reports.
  Blind spot-check (2026-12-10): two blind reviewers labeled a stratified sample of 24 spec files, 12 the judge called specified and 12 it called not specified, one per task.
  They agreed with 11 of the 12 "not specified" labels but only 7 of the 12 "specified" ones; of the 5 overturned, one checked by hand was a source-text check the judge's own rule calls not specified.
  So the judge's "not specified" can be trusted and its "specified" leans generous: the true unspecified share with the interface is likely higher than 68%, plausibly near 80%, though 12 units give a wide range.
  Before e006 uses "specified" as a stratum, every specified label gets the full blind review (two reviewers and settlers, as on the public packs).
  What the tickets leave out (694 gap reasons, grouped and checked on a random 25; share of the 190 unspecified spec files): a rule choice among reasonable ones 40%, exact internal names 36%, tests that read the source as text 34%, exact user-facing wording 31%, edge cases 28%, format and order 18%, out of the ticket's scope or against it 17%, error contract 15%, data shape 15%.
  For 12% of those spec files the only gaps are source-text checks or out-of-scope checks, which no ticket can fix; the rest is a checklist for the refine step, kept with the private pack.

### Measurement problems found and fixed

- **One spec file that failed to load made Playwright run no tests at all** (found 2026-12-08 on the private pack's first 15 builds, 6 of them invalid for it). A task's hidden specs often import a module the fix creates, so before the fix they cannot load, and Playwright then reports "No tests found" for the whole suite. In grading the same would have scored an agent that never created the module, or broke any import, as an infrastructure failure. A runner in the node image (`docker/node/playwright-suite.mjs`) now lists the tests first, leaves out the files that fail to load, runs the rest and records the left-out files; their tests have no result, so they count as not passing. The 6 tasks are being rebuilt; the first two are valid, each with its hidden spec recorded as unloadable for a missing module.

- **A test worker killed for memory looked like a failing test** (found 2026-12-08 on the private pack's first suite runs, before any task was built). With 4 workers in 7.75 GB, 10 tests failed only because the machine killed their worker, and which tests depends on timing. In a build that marks tests broken at random; in grading it would score an agent failure for the machine. The harness now reads a killed worker's tests as a crash, and a run with a crash as one that did not run: a build stops, and a trial is an infrastructure failure, retried under the pre-registered rule.
- **At 4 workers in 14 GB, the private pack's newer commits still lost workers** (found 2026-12-09, overnight build). 41 of 97 baselines had one or two tests killed, nearly all in three heavy spec files that only newer commits have, so the build stopped on every task after the first few dozen. The same files pass alone in one worker (47 tests in 41 s). The harness now runs the spec files of a killed worker once more, alone and in one worker, and their tests take that run's outcomes; a file killed even alone is still a crash. The trial grade and the task record which files were run again. The 44 tasks not yet built are being built again.
- **A fix that adds a binary file could not be reversed** (found 2026-12-10, private pack). The patch the build reverses to make the agent's starting tree was written without binary content, so git refused to apply a pull request that added five screenshot images, and the task was marked `reverse_failed`. The patch now carries binary files in full. No task in the public packs was affected: none of black's 49 reversal failures involves a binary file, and the other packs have none.

- **A fix that changed screenshot images made the judge prompt fail** (found 2026-12-10, private pack). The judge pastes every test support file the fix changed into its prompt, and five changed PNG screenshots came through as undecodable bytes, so the prompt could not be sent and the task was never judged. A binary support file now shows as a one-line note; a test covers it.
- **Most of the private pack's first-pass judge labels were never committed** (found 2026-12-10). Only 11 of 79 were in the pack's history when the statements changed; the rest were recovered from the judge's log, which is now kept with the pack. From now on labels are committed before a rejudge.
- **One task's interface section is a 335,000-character generated type** (found 2026-12-10, private pack). The interface lists the database type the tests use, and for one task that is the whole generated schema type. The median section is 1,900 characters; the next largest is 24,000. To fix before e006, so no agent gets a section that size.
- A trial could pass by editing another test to agree with its fix; grading now restores the whole tests folder, and e002 was regraded.
- Diffs read in text mode lost CRLF line endings, which wrongly excluded a task.
- Old black test suites crash under today's pytest; environments are now pinned to each merge date.
- Relabeling after an experiment silently changed its unit tables; each experiment now keeps a label snapshot.
- One settlement of a review disagreement rested on a false claim about the pre-fix code; rerunning the hidden tests caught it.

## Ideas and candidate experiments

None of these is approved yet.

1. **Rewrite the issue.**
   Take not fully specified tasks, add only the missing details to the issue (an exact message, the extra cases) without hinting at the fix, and rerun the same models.
   It would show whether better written issues cause better agent results, which would carry over to how tickets for agents are written.
   Devon called the underlying finding one to use in the future.
   Done as e005 (2026-12-08; see Findings).
2. **The project's own context file.**
   sqlglot ships `CLAUDE.md` and `AGENTS.md`: compare agents with and without them on the same tasks.
3. **Repeat e003's most interesting comparison on sqlglot**, to see whether it holds on a second repository: Opus against Sonnet, the only called difference, and a fragile one.
   Done as e004 (2026-12-06; see Findings).
4. **Effort**: Opus at medium against Opus at high.
5. **Judge cost**: `spec-v3` did as well as `spec-v4` without reading the code; use it if judging cost matters, and record the judge's time per unit next time.
6. **The rest of sqlglot**: done on 2026-12-05 (300 valid tasks, 126 in the headline set).
7. **A realistic checkout**: give the agent's workspace the generated files an install writes (black's `_black_version.py`), as the grading image already does; a change to the agent's environment, so it starts with a new experiment and is stated in its pre-registration.
8. **Label pull-request-added tests that already pass**: extend the task statement check to them, so a hidden test that decides a task is always judged.
9. **State the interface** (chosen for the private pack, Plan step 5).
   Add to each task statement the files, exported names and signatures the hidden tests use, taken from the fix's diff, and compare solve rates with and without it.
   It came from the private-codebase spike, where most hidden tests import a file the fix creates; it would also apply to the TypeScript target of Plan step 6.
10. **A rewrite without the tests** (from e005).
    e005's writer saw the hidden tests, so its +82 points is what a fully specified ticket is worth, not what a person can write.
    A writer that sees only the issue and the code before the fix, told to state the expected behavior and edge cases a reviewer would want, would measure what a ticket-writing habit gains, which is the number a team can act on.
    The same design as e005 on the same tasks, with a third arm, would place it between 5% and 87%.

## Open questions

- Does the Haiku and Sonnet result on black hold on sqlglot, whose issues usually carry the exact SQL in and out?
- Answered 2026-12-06: does e003's Opus lead hold on sqlglot? No difference can be called (+3 points, interval -1 to +7), on tasks near the ceiling for both models.
- Answered 2026-12-04: how many sqlglot tasks are fully specified? 49 of 116 (42%), close to black-at-merge's 36 of 79 (46%).
- Answered 2026-12-04: does the judge do as well on sqlglot, where its pre-fix failure shows only a test's first failing assertion? Better: 91% agreement with the review.
