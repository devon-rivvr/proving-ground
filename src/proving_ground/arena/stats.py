"""Paired statistics over tasks: resolve rates, differences, bootstrap intervals and MDE.

The unit of analysis is the task. Trials of the same arm on the same task are averaged
into a per-task resolve rate, and arms are compared by the per-task difference, so the
same tasks are compared with each other and task difficulty cancels out. Intervals come
from resampling tasks (a cluster bootstrap), because trials on one task are not
independent.
"""

from __future__ import annotations

import random
import statistics
from collections.abc import Callable, Sequence
from statistics import NormalDist


def bootstrap_ci(
    values: Sequence[float],
    *,
    resamples: int,
    alpha: float,
    seed: int,
    stat: Callable[[Sequence[float]], float] = statistics.fmean,
) -> tuple[float, float]:
    """Percentile bootstrap interval of a statistic over the given per-task values."""
    if not values:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    n = len(values)
    draws = sorted(stat([values[rng.randrange(n)] for _ in range(n)]) for _ in range(resamples))
    lo = draws[int((alpha / 2) * resamples)]
    hi = draws[min(int((1 - alpha / 2) * resamples), resamples - 1)]
    return (lo, hi)


def interval_label(alpha: float) -> str:
    """The confidence level of a two-sided interval at this alpha, such as "95%" or "97.5%"."""
    return f"{(1 - alpha) * 100:.4g}%"


def mde(n_tasks: int, sd: float, *, alpha: float, power: float) -> float:
    """Smallest true mean difference a two-sided paired test detects with the given power."""
    if n_tasks <= 0:
        return float("inf")
    z = NormalDist()
    return (z.inv_cdf(1 - alpha / 2) + z.inv_cdf(power)) * sd / n_tasks**0.5


def per_task_rates(
    rows: Sequence[dict], arms: Sequence[str], tasks: Sequence[int]
) -> dict[int, dict[str, tuple[int, int]]]:
    """task -> arm -> (resolved, scored trials). Excluded trials are not scored."""
    rates: dict[int, dict[str, tuple[int, int]]] = {t: {a: (0, 0) for a in arms} for t in tasks}
    for row in rows:
        if row["outcome"] not in ("resolved", "agent_failure"):
            continue
        resolved, n = rates[row["task"]][row["arm"]]
        rates[row["task"]][row["arm"]] = (resolved + (row["outcome"] == "resolved"), n + 1)
    return rates


def arm_values(rates: dict[int, dict[str, tuple[int, int]]], arm: str) -> list[float]:
    return [r / n for t in rates for r, n in [rates[t][arm]] if n]


def paired_differences(rates: dict[int, dict[str, tuple[int, int]]], base: str, other: str) -> list[float]:
    """Per-task (other - base) resolve rate, for tasks scored in both arms."""
    out = []
    for arms in rates.values():
        (rb, nb), (ro, no) = arms[base], arms[other]
        if nb and no:
            out.append(ro / no - rb / nb)
    return out


def bootstrap_diff_unpaired(
    a: Sequence[float], b: Sequence[float], *, resamples: int, alpha: float, seed: int
) -> tuple[float, float]:
    """Interval for mean(b) - mean(a) when a and b are different tasks: resample each group."""
    if not a or not b:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    draws = sorted(
        statistics.fmean([b[rng.randrange(len(b))] for _ in b])
        - statistics.fmean([a[rng.randrange(len(a))] for _ in a])
        for _ in range(resamples)
    )
    return draws[int((alpha / 2) * resamples)], draws[min(int((1 - alpha / 2) * resamples), resamples - 1)]
