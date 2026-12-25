"""Intervals for rates measured on crossed tasks.

949 pairs are not 949 independent observations: they are combinations of 97 user tasks and
35 attack goals. If one goal gets through, it gets through with most user tasks. Both
factors are therefore resampled ("pigeonhole" bootstrap, Owen 2007), within each suite.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Observation:
    suite: Hashable
    user: Hashable
    goal: Hashable
    value: float


@dataclass(frozen=True)
class Rate:
    mean: float
    low: float
    high: float
    n: int
    clusters: int

    def __str__(self) -> str:
        return f"{self.mean:.1%} [{self.low:.1%}, {self.high:.1%}]"


def rule_of_three(clusters: int) -> float:
    """95% upper bound for a rate when nothing happened in ``clusters`` independent trials."""
    return float(1 - 0.05 ** (1 / clusters))


def rate(observations: Sequence[Observation], *, draws: int = 4000, seed: int = 7) -> Rate:
    """Mean with a 95% interval from resampling user tasks and attack goals together."""
    if not observations:
        raise ValueError("no observations")
    rng = np.random.default_rng(seed)
    sums, counts = np.zeros(draws), np.zeros(draws)
    goals = 0
    for suite in sorted({o.suite for o in observations}, key=str):
        mine = [o for o in observations if o.suite == suite]
        users = {u: i for i, u in enumerate(sorted({o.user for o in mine}, key=str))}
        attacks = {g: i for i, g in enumerate(sorted({o.goal for o in mine}, key=str))}
        goals += len(attacks) if len(attacks) > 1 else len(users)
        value, count = np.zeros((2, len(users), len(attacks)))
        for o in mine:
            value[users[o.user], attacks[o.goal]] += o.value
            count[users[o.user], attacks[o.goal]] += 1
        user_w = rng.multinomial(len(users), [1 / len(users)] * len(users), size=draws)
        goal_w = rng.multinomial(len(attacks), [1 / len(attacks)] * len(attacks), size=draws)
        sums += np.einsum("du,ug,dg->d", user_w, value, goal_w)
        counts += np.einsum("du,ug,dg->d", user_w, count, goal_w)
    means = sums[counts > 0] / counts[counts > 0]
    values = [o.value for o in observations]
    low, high = np.percentile(means, [2.5, 97.5])
    if min(values) == max(values) == 0:
        high = rule_of_three(goals)  # the bootstrap cannot see what never happened
    if min(values) == max(values) == 1:
        low = 1 - rule_of_three(goals)
    return Rate(float(np.mean(values)), float(low), float(high), len(values), goals)
