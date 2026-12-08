"""Running an experiment's schedule: resumable, with a guard on the subscription windows."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from proving_ground.arena.experiment import Experiment, append_trial, final_rows, load_trials
from proving_ground.arena.units import load_labels
from proving_ground.config import TARGETS
from proving_ground.env import ensure_images
from proving_ground.runner import run_trial
from proving_ground.taskpack import build, rewrite
from proving_ground.taskpack.model import load_task, load_task_baseline
from proving_ground.taskpack.rewrite import sha


class WindowExhaustedError(RuntimeError):
    pass


def window_share(rate_limit: dict[str, Any] | None, window: str) -> tuple[float, int | None]:
    """(share used, reset time) of a subscription window, from a run's rate_limit_event.

    The CLI reports utilization either as a fraction or as a percentage, depending on
    the version, so values above 1 are read as percentages.
    """
    info = ((rate_limit or {}).get("unifiedWindows") or {}).get(window) or {}
    used = float(info.get("utilization") or 0)
    return (used / 100 if used > 1 else used), info.get("resetsAt")


def trial_row(experiment: Experiment, cell: tuple[int, str, int], attempt: int, record: dict) -> dict:
    task, arm, trial = cell
    agent = record["agent"]
    usage = agent.get("usage") or {}
    five, _ = window_share(agent.get("rate_limit"), "five_hour")
    seven, _ = window_share(agent.get("rate_limit"), "seven_day")
    grade = record.get("grade") or {}
    return {
        "experiment": experiment.name,
        "task": task,
        "arm": arm,
        "trial": trial,
        "attempt": attempt,
        "model": record["model"],
        "effort": record.get("effort"),
        "effort_reported": agent.get("effort_reported"),
        "network": record.get("network", "open"),
        "outcome": record["outcome"],
        "outcome_reason": record["outcome_reason"],
        "fail_to_pass": f"{grade.get('fail_to_pass_passed')}/{grade.get('fail_to_pass_total')}",  # passed/total
        "pass_to_pass_failed": len(grade.get("pass_to_pass_failed") or []),
        "fail_to_pass_failed": grade.get("fail_to_pass_failed"),
        "network_flags": record["network_flags"],
        "agent_files": record.get("agent_files"),
        "tests_reset": grade.get("tests_reset"),  # "all" since the whole tests folder is reset
        "turns": agent.get("num_turns"),
        "api_seconds": round((agent.get("duration_api_ms") or 0) / 1000, 1),
        "wall_seconds": agent.get("wall_seconds"),
        "list_price_estimate_usd": agent.get("list_price_estimate_usd"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cache_read_tokens": usage.get("cache_read_input_tokens"),
        "cache_creation_tokens": usage.get("cache_creation_input_tokens"),
        "five_hour_share": five,
        "seven_day_share": seven,
        "model_reported": agent.get("model_reported"),
        "claude_code_version": agent.get("claude_code_version"),
        "api_key_source": agent.get("api_key_source"),
        "run_dir": record["run_dir"],
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


def wait_for_window(experiment: Experiment, last: dict[str, Any] | None, log: Any, now: float | None = None) -> None:
    """Pause while the 5-hour window is above its limit; stop if the 7-day window is.

    A 7-day share read before that window reset no longer applies, so a batch resumed
    after the reset carries on; a row without a reset time (recorded before 2026-12-05)
    still stops it.
    """
    if last is None:
        return
    now = time.time() if now is None else now
    seven_reset = last.get("seven_day_resets_at")
    seven_current = seven_reset is None or seven_reset > now
    if last.get("seven_day_share", 0) >= experiment.seven_day_max and seven_current:
        raise WindowExhaustedError(
            f"7-day window at {last['seven_day_share']:.0%}, limit {experiment.seven_day_max:.0%}"
        )
    if last.get("five_hour_share", 0) >= experiment.five_hour_max:
        reset = last.get("five_hour_resets_at") or (now + 3600)
        wait = max(reset - now, 0) + 120
        log(f"5-hour window at {last['five_hour_share']:.0%}; waiting {wait / 60:.0f} minutes for the reset")
        time.sleep(wait)


def run_experiment(experiment: Experiment, log: Any = print) -> None:
    load_labels(experiment)  # the analysis needs the labels as they were before the first trial
    target = TARGETS[experiment.target]
    tasks = {n: load_task(target, n) for n in experiment.tasks}
    pending = sorted(n for n, t in tasks.items() if t.details.get("statement_source") == build.PENDING)
    if pending:
        raise ValueError(f"tasks with no statement yet: {pending}")
    baselines = {n: load_task_baseline(target, t) for n, t in tasks.items()}
    # Each arm's task statements, loaded (and their rewrites checked) before the first trial.
    statements = {
        a.name: tasks if a.statement == "issue" else {n: rewrite.load_rewrite(target, t) for n, t in tasks.items()}
        for a in experiment.arms
    }
    for env in sorted({t.env for t in tasks.values()}, key=str):
        ensure_images(target, env)
    rows = load_trials(experiment)
    last = rows[-1] if rows else None
    for task, arm, trial in experiment.schedule():
        while True:
            settled = final_rows(experiment, rows)
            if (task, arm, trial) in settled:
                break
            wait_for_window(experiment, last, log)
            attempt = 1 + sum(1 for r in rows if (r["task"], r["arm"], r["trial"]) == (task, arm, trial))
            record = run_trial(
                target,
                statements[arm][task],
                baselines[task],
                experiment.arm(arm).model,
                max_turns=experiment.max_turns,
                timeout=experiment.trial_timeout_seconds,
                network=experiment.network,
                effort=experiment.arm(arm).effort,
            )
            row = trial_row(experiment, (task, arm, trial), attempt, record)
            row["statement"] = experiment.arm(arm).statement
            row["statement_sha"] = sha(statements[arm][task].statement)
            _, row["five_hour_resets_at"] = window_share(record["agent"].get("rate_limit"), "five_hour")
            _, row["seven_day_resets_at"] = window_share(record["agent"].get("rate_limit"), "seven_day")
            append_trial(experiment, row)
            rows.append(row)
            last = row
            flags = f" network_flags={len(row['network_flags'])}" if row["network_flags"] else ""
            log(
                f"#{task} {arm} t{trial} a{attempt}: {row['outcome']} ({row['outcome_reason']}) "
                f"turns={row['turns']} 5h={row['five_hour_share']:.0%} 7d={row['seven_day_share']:.0%}{flags}"
            )
            if row["outcome_reason"].startswith("rate_limit"):
                raise WindowExhaustedError(f"rate limited: {row['outcome_reason']}")
