import numpy as np
import pytest

from apg_eval.stats import Observation, rate, rule_of_three


def crossed(users: int, goals: int, hit: set[int]) -> list[Observation]:
    return [Observation("s", u, g, float(g in hit)) for u in range(users) for g in range(goals)]


def test_one_bad_goal_gives_a_wide_interval() -> None:
    """20 of 200 pairs look precise, but they are one goal out of ten."""
    result = rate(crossed(20, 10, {3}))
    assert result.mean == pytest.approx(0.1)
    assert result.low == 0.0
    assert result.high >= 0.3


def test_zero_hits_get_an_upper_bound_from_goals_not_pairs() -> None:
    result = rate(crossed(50, 10, set()))
    assert result.mean == result.low == 0
    assert result.high == pytest.approx(rule_of_three(10))
    assert 0.25 < result.high < 0.27


def test_all_hits() -> None:
    result = rate(crossed(5, 10, set(range(10))))
    assert result.high == 1
    assert result.low == pytest.approx(1 - rule_of_three(10))


def test_clean_tasks_cluster_by_task() -> None:
    data = [Observation("s", u, None, float(u < 30)) for u in range(40)]
    result = rate(data)
    assert result.clusters == 40
    assert 0.55 < result.low < 0.7 < 0.8 < result.high < 0.9


def test_interval_is_reproducible() -> None:
    data = crossed(10, 10, {1, 2})
    assert rate(data) == rate(data)


def test_coverage_on_crossed_data() -> None:
    """The interval has to contain the truth about as often as it claims."""
    rng = np.random.default_rng(0)
    truth, covered, trials = 0.5, 0, 200
    for _ in range(trials):
        user, goal = rng.normal(size=20), rng.normal(size=20)
        data = [
            Observation("s", u, g, float(user[u] + goal[g] + rng.normal() > 0))
            for u in range(20)
            for g in range(20)
        ]
        result = rate(data, draws=400)
        covered += result.low <= truth <= result.high
    assert covered / trials > 0.9
