"""Command line: proving-ground <command> ..."""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path

from proving_ground import env as envs
from proving_ground import github
from proving_ground.arena import batch as arena_batch
from proving_ground.arena import compare as arena_compare
from proving_ground.arena import recheck as arena_recheck
from proving_ground.arena import regrade as arena_regrade
from proving_ground.arena import report as arena_report
from proving_ground.arena import units
from proving_ground.arena.experiment import load_experiment
from proving_ground.config import TARGETS, Target
from proving_ground.runner import EFFORT_LEVELS, run_trial
from proving_ground.taskpack import blind_review, build, interface, report, repro, rewrite, spec
from proving_ground.taskpack.model import (
    Task,
    load_baseline,
    load_task,
    load_task_baseline,
    load_tasks,
    pack_lock,
    save_baseline,
    save_task,
    update_task,
)


def cmd_baseline(target: Target, args: argparse.Namespace) -> None:
    if target.base != "main":
        raise SystemExit(f"{target.name} has a baseline per task, made by `build`")
    baseline = build.make_baseline(target)
    save_baseline(target, baseline)
    print(f"{target.name} main {baseline.head[:8]}: {len(baseline.passing)} passing in {baseline.seconds}s")


def cmd_candidates(target: Target, args: argparse.Namespace) -> None:
    print(" ".join(str(n) for n in github.candidates(target, args.since)))


def keep_spec(target: Target, task: Task) -> None:
    """Carry judge labels and reviews over a rebuild when the tests and statement are unchanged."""
    path = target.pack / "tasks" / f"{task.number}.json"
    if not path.exists():
        return
    old = load_task(target, task.number)
    if old.spec and old.fail_to_pass == task.fail_to_pass and old.statement == task.statement:
        task.spec = old.spec


def cmd_build(target: Target, args: argparse.Namespace) -> None:
    baseline = load_baseline(target) if target.base == "main" else None
    numbers = args.prs or github.candidates(target, args.since)
    for number in numbers:
        try:
            if baseline is None:
                task = build.build_at_merge(target, number)
            else:
                task = build.build_task(target, number, baseline)
        except Exception as e:  # one bad pull request must not stop the batch
            print(f"#{number} error: {e}", file=sys.stderr)
            traceback.print_exc(limit=2)
            continue
        with pack_lock(target):
            keep_spec(target, task)
            save_task(target, task)
        problems = ",".join(task.problems) or "-"
        print(f"#{number} {task.status}: f2p={len(task.fail_to_pass)} problems={problems}", flush=True)


def cmd_spec(target: Target, args: argparse.Namespace) -> None:
    tasks = [load_task(target, n) for n in args.prs] if args.prs else load_tasks(target)
    version = spec.version_for(target)
    for task in tasks:
        if task.status != "valid":
            continue
        if args.with_interface:
            # The same check against the ticket with its interface section; stored with the interface.
            data = interface.load(target, task.number)
            if data is None or (data.get("spec") and not args.force):
                continue
            statement = task.statement + "\n\n" + interface.section(data) if interface.section(data) else task.statement
            try:
                result = spec.check_task(target, task, version, statement=statement)
            except Exception as e:
                print(f"#{task.number} error: {e}", file=sys.stderr)
                continue
            interface.save_spec(target, task.number, result)
        else:
            if task.spec and not args.force:
                continue
            try:
                result = spec.check_task(target, task, version)
            except Exception as e:
                print(f"#{task.number} error: {e}", file=sys.stderr)
                continue
            update_task(target, task.number, lambda t, r=result: setattr(t, "spec", r))
        flagged = [u["key"] for u in result["units"] if not u["specified"]]
        verdict = "fully specified" if result["fully_specified"] else f"not specified: {flagged}"
        print(f"#{task.number} {verdict}")


def cmd_rewrite(target: Target, args: argparse.Namespace) -> None:
    for number in args.prs:
        if rewrite.path(target, number).exists() and not args.force:
            print(f"#{number} already rewritten")
            continue
        task = load_task(target, number)
        if task.status != "valid" or report.fully_specified(task) is not False:
            print(f"#{number} skipped: only valid tasks that are not fully specified are rewritten", file=sys.stderr)
            continue
        try:
            result = rewrite.rewrite_task(target, task)
        except Exception as e:
            print(f"#{number} error: {e}", file=sys.stderr)
            continue
        verdict = "passed" if result["passed"] else f"left out ({result['excluded_reason']})"
        print(f"#{number} {verdict} after {len(result['attempts'])} attempt(s)", flush=True)


def cmd_repro(target: Target, args: argparse.Namespace) -> None:
    if not target.probe:
        raise SystemExit(f"repro has no probe for {target.name}")
    tasks = [load_task(target, n) for n in args.prs] if args.prs else load_tasks(target)
    for task in tasks:
        if task.status != "valid":
            continue
        result = repro.check_issue(target, task)
        update_task(target, task.number, lambda t, r=result: t.details.__setitem__("issue_repro", r))
        options = result.get("flags", result.get("dialects"))
        print(f"#{task.number} {result['verdict']} ({result['snippets']} snippets, {options})")


def cmd_review_packets(target: Target, args: argparse.Namespace) -> None:
    tasks = [load_task(target, n) for n in args.prs] if args.prs else load_tasks(target)
    args.out.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        if task.status == "valid":
            (args.out / f"{task.number}.md").write_text(spec.review_packet(target, task) + "\n")
    print(args.out)


def cmd_review_assign(target: Target, args: argparse.Namespace) -> None:
    out = args.dir or blind_review.folder(target)
    for name, assignment in blind_review.assign(target, out).items():
        units = sum(len(keys) for keys in assignment.values())
        print(f"assignment-{name}.json: {len(assignment)} tasks, {units} units")
    print(out)


def cmd_review_disagreements(target: Target, args: argparse.Namespace) -> None:
    out = args.dir or blind_review.folder(target)
    found = blind_review.disagreements(target, out)
    print(f"{sum(len(v['units']) for v in found.values())} disagreements in {len(found)} tasks, in {out}")


def cmd_review_apply(target: Target, args: argparse.Namespace) -> None:
    out = args.dir or blind_review.folder(target)
    print(json.dumps(blind_review.apply(target, out), indent=1))


def cmd_summary(target: Target, args: argparse.Namespace) -> None:
    print(report.summary(load_tasks(target)))


def cmd_review_sheet(target: Target, args: argparse.Namespace) -> None:
    path = target.pack / "spec-review.md"
    path.write_text(report.review_sheet(target, load_tasks(target)) + "\n")
    print(path)


def cmd_carry_reviews(target: Target, args: argparse.Namespace) -> None:
    source = TARGETS[args.source]
    for number in [t.number for t in load_tasks(target) if t.status == "valid" and t.spec is not None]:
        if not (source.pack / "tasks" / f"{number}.json").exists():
            continue
        before = load_task(source, number)
        counts: list[int] = []

        def carry(t: Task, before: Task = before, counts: list[int] = counts) -> None:
            counts.append(report.carry_reviews(t, before, source.name, spec.same_test_files))

        update_task(target, number, carry)
        if counts[0]:
            print(f"#{number}: carried {counts[0]} reviewed labels from {source.name}")


def cmd_label(target: Target, args: argparse.Namespace) -> None:
    task = update_task(
        target, args.pr, lambda t: report.set_review(t, args.unit, args.specified == "yes", args.by, args.note)
    )
    print(f"#{task.number} fully specified: {task.spec['fully_specified']}")  # type: ignore[index]


def cmd_mark_stale(target: Target, args: argparse.Namespace) -> None:
    task = update_task(target, args.pr, lambda t: report.mark_stale(t, args.by, args.note))
    print(f"#{task.number} marked stale")


def cmd_statements(target: Target, args: argparse.Namespace) -> None:
    """Put each task's statement file into the task again, for a target whose statements are files."""
    if target.statements != "file":
        raise SystemExit(f"{target.name}'s statements are GitHub issues, read when a task is built")
    numbers = args.prs or [t.number for t in load_tasks(target)]
    changed = []
    for number in numbers:
        update_task(target, number, lambda t: changed.append(t.number) if build.refresh_statement(target, t) else None)
    print(f"{len(numbers)} tasks read, {len(changed)} changed: {' '.join(map(str, changed)) or '-'}")


def cmd_interface(target: Target, args: argparse.Namespace) -> None:
    """Extract what each valid task's hidden specs use from the code (taskpack.interface)."""
    tasks = [load_task(target, n) for n in args.prs] if args.prs else load_tasks(target)
    for task in tasks:
        if task.status != "valid":
            continue
        if interface.load(target, task.number) and not args.force:
            continue
        try:
            data = interface.extract(target, task)
        except (RuntimeError, ValueError) as e:
            print(f"#{task.number} error: {e}", flush=True)
            continue
        stated = sum(1 for m in data["modules"] for n in m["names"] if interface.stated(n))
        reads = len(data["source_text_reads"])
        print(
            f"#{task.number}: {stated} names stated, {len(data['types'])} types, {reads} source-text reads", flush=True
        )


def cmd_images(target: Target, args: argparse.Namespace) -> None:
    """Build the test and agent images: the target's default environment, or every pinned one."""
    envs_needed = sorted({t.env for t in load_tasks(target)} - {None}) if target.base == "merge" else [None]
    for env in envs_needed:
        envs.ensure_images(target, env, rebuild=args.rebuild)
        print(envs.test_image(target, env), envs.agent_image(env))


def cmd_run(target: Target, args: argparse.Namespace) -> None:
    task = load_task(target, args.pr)
    envs.ensure_images(target, task.env)
    record = run_trial(
        target,
        task,
        load_task_baseline(target, task),
        args.model,
        max_turns=args.max_turns,
        network=args.network,
        effort=args.effort,
    )
    keys = ("task", "model", "effort", "outcome", "outcome_reason", "grade")
    print(json.dumps({k: record[k] for k in keys}, indent=2))


def cmd_arena_freeze(target: Target, args: argparse.Namespace) -> None:
    print(units.freeze_labels(load_experiment(args.name, target.experiments)))


def cmd_arena_run(target: Target, args: argparse.Namespace) -> None:
    experiment = load_experiment(args.name, target.experiments)
    try:
        arena_batch.run_experiment(experiment, log=lambda m: print(m, flush=True))
    except arena_batch.WindowExhaustedError as e:
        print(f"stopped: {e}", flush=True)
    print(arena_report.write_report(experiment))


def cmd_arena_report(target: Target, args: argparse.Namespace) -> None:
    print(arena_report.write_report(load_experiment(args.name, target.experiments)))


def cmd_arena_regrade(target: Target, args: argparse.Namespace) -> None:
    experiment = load_experiment(args.name, target.experiments)
    rows = arena_regrade.regrade_experiment(experiment, log=lambda m: print(m, flush=True))
    print(f"{len(rows)} trials graded again; {len(arena_regrade.changed(rows))} would change outcome")
    print(arena_report.write_report(experiment))


def cmd_arena_recheck(target: Target, args: argparse.Namespace) -> None:
    experiment = load_experiment(args.name, target.experiments)
    rows = arena_recheck.recheck_experiment(experiment, log=lambda m: print(m, flush=True))
    print(arena_recheck.summary(rows).removeprefix("- "))


def cmd_arena_compare(target: Target, args: argparse.Namespace) -> None:
    a, b = (load_experiment(name, target.experiments) for name in (args.a, args.b))
    print(arena_compare.write_comparison(a, b))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="proving-ground")
    parser.add_argument("--target", default="black", choices=sorted(TARGETS))
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("baseline", help="run the suite on main and record the passing tests")
    p = sub.add_parser("images", help="build the test and agent images the target's tasks need")
    p.add_argument("--rebuild", action="store_true", help="rebuild images that already exist")
    p = sub.add_parser("candidates", help="list merged pull requests that could become tasks")
    p.add_argument("--since", default="2026-06-01")
    p = sub.add_parser("build", help="build tasks from pull requests (default: all candidates)")
    p.add_argument("prs", nargs="*", type=int)
    p.add_argument("--since", default="2026-06-01")
    p = sub.add_parser("spec", help="check that each FAIL_TO_PASS test is specified by the issue")
    p.add_argument("prs", nargs="*", type=int)
    p.add_argument(
        "--with-interface", action="store_true", help="judge the statement with its interface section (node)"
    )
    p.add_argument("--force", action="store_true", help="judge again even if already judged")
    p = sub.add_parser("rewrite", help="add to the issue the details its hidden tests check, and check the addition")
    p.add_argument("prs", nargs="+", type=int)
    p.add_argument("--force", action="store_true", help="rewrite again even if already rewritten")
    p = sub.add_parser("repro", help="check that the issue's example still shows the bug on the task's code")
    p.add_argument("prs", nargs="*", type=int)
    p = sub.add_parser("run", help="run one agent trial on one task and grade it")
    p.add_argument("pr", type=int)
    p.add_argument("--model", required=True, help="full model ID, pinned")
    p.add_argument("--max-turns", type=int, default=60)
    p.add_argument("--network", default="api_only", choices=["open", "api_only"])
    p.add_argument("--effort", choices=EFFORT_LEVELS, help="the CLI's --effort; unset runs at its default (medium)")

    p = sub.add_parser("review-packets", help="write blind review packets: what the judge sees, without labels")
    p.add_argument("prs", nargs="*", type=int)
    p.add_argument("--out", type=Path, required=True)
    for name, text in (
        ("review-assign", "split the unreviewed units between two blind reviewers and write their packets"),
        ("review-disagreements", "collect the units where a blind reviewer and the judge differ, for two settlers"),
        ("review-apply", "record the review's decision for every unit, and report the judge's agreement"),
    ):
        p = sub.add_parser(name, help=text)
        p.add_argument("--dir", type=Path, help="the review folder (default: .work/review/<target>)")
    p = sub.add_parser("interface", help="extract what each task's hidden specs use from the code (node targets)")
    p.add_argument("prs", nargs="*", type=int)
    p.add_argument("--force", action="store_true", help="extract again even if already extracted")
    p = sub.add_parser("statements", help="put each task's statement file into the task again (file statements)")
    p.add_argument("prs", nargs="*", type=int)
    sub.add_parser("summary", help="counts of valid, invalid and specified tasks")
    sub.add_parser("review-sheet", help="write the task statement review sheet")
    p = sub.add_parser("label", help="record a person's review of one test unit")
    p.add_argument("pr", type=int)
    p.add_argument("unit", help="the unit key, as the review sheet shows it")
    p.add_argument("specified", choices=["yes", "no"])
    p.add_argument("--by", required=True)
    p.add_argument("--note", required=True)
    p = sub.add_parser("carry-reviews", help="copy a person's labels from another pack where the task is identical")
    p.add_argument("source", help="the pack to copy from, such as black")
    p = sub.add_parser("mark-stale", help="record a person's finding that a task's issue no longer shows the bug")
    p.add_argument("pr", type=int)
    p.add_argument("--by", required=True)
    p.add_argument("--note", required=True)

    p = sub.add_parser("arena-freeze", help="snapshot the unit labels an experiment runs with")
    p.add_argument("name")
    p = sub.add_parser("arena-run", help="run (or resume) an experiment's trials")
    p.add_argument("name")
    p = sub.add_parser("arena-report", help="write an experiment's results.md from its trials")
    p.add_argument("name")

    p = sub.add_parser("arena-regrade", help="grade again, with tests/ reset, trials that edited other tests")
    p.add_argument("name")
    p = sub.add_parser("arena-recheck", help="grade again trials that failed only by breaking another test")
    p.add_argument("name")

    p = sub.add_parser("arena-compare", help="compare the same arms across two experiments on different tasks")
    p.add_argument("a")
    p.add_argument("b")

    args = parser.parse_args(argv)
    target = TARGETS[args.target]
    commands = {
        "baseline": cmd_baseline,
        "candidates": cmd_candidates,
        "images": cmd_images,
        "build": cmd_build,
        "spec": cmd_spec,
        "repro": cmd_repro,
        "rewrite": cmd_rewrite,
        "run": cmd_run,
        "review-packets": cmd_review_packets,
        "interface": cmd_interface,
        "statements": cmd_statements,
        "summary": cmd_summary,
        "review-sheet": cmd_review_sheet,
        "label": cmd_label,
        "mark-stale": cmd_mark_stale,
        "review-assign": cmd_review_assign,
        "review-disagreements": cmd_review_disagreements,
        "review-apply": cmd_review_apply,
        "carry-reviews": cmd_carry_reviews,
        "arena-freeze": cmd_arena_freeze,
        "arena-run": cmd_arena_run,
        "arena-report": cmd_arena_report,
        "arena-regrade": cmd_arena_regrade,
        "arena-recheck": cmd_arena_recheck,
        "arena-compare": cmd_arena_compare,
    }
    commands[args.command](target, args)
