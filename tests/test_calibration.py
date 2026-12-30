import math

import numpy as np
import pytest
from scipy import stats

from fluke.compiled import Floats
from fluke.models.calibration import (
    KNOWN,
    LEVELS,
    MEMORY,
    NEIGHBOURS,
    RATE,
    adaptive_reach,
    chance_of_a_rise,
    ranges,
)


def plain_reach(errors: Floats, level: float, horizon: int) -> Floats:
    """The same rule, written down slowly and in other words."""
    reach: list[float] = []
    for t in range(len(errors)):
        known = [float(e) for e in errors[: max(t - horizon + 1, 0)] if not math.isnan(e)]
        misses = [
            float(errors[s] > reach[s])
            for s in range(max(t - horizon + 1, 0))
            if not math.isnan(errors[s]) and not math.isnan(reach[s])
        ]
        if len(known) < KNOWN or math.isnan(errors[t - horizon]):
            reach.append(math.nan)
            continue
        asked = (1 - level) + RATE * sum((1 - level) - miss for miss in misses)
        have = sorted(known[-MEMORY:])
        place = math.ceil((len(have) + 1) * (1 - asked) - 1e-9)
        reach.append(have[min(max(place, 1), len(have)) - 1])
    return np.array(reach)


@pytest.mark.parametrize("horizon", [1, 5])
def test_the_reach_agrees_with_a_plain_version(horizon: int) -> None:
    random = np.random.default_rng(1)
    errors = np.abs(random.standard_normal(900)) * np.repeat([1.0, 3.0, 0.5], 300)
    errors[:40] = np.nan
    for level in LEVELS:
        found = adaptive_reach(errors, level, horizon)
        np.testing.assert_array_equal(found, plain_reach(errors, level, horizon))
        assert np.isnan(found[: 40 + KNOWN + horizon - 1]).all()
        assert not np.isnan(found[40 + KNOWN + horizon - 1 :]).any()


def test_the_reach_uses_no_error_that_is_not_known_yet() -> None:
    random = np.random.default_rng(2)
    errors = np.abs(random.standard_normal(1000))
    whole = ranges(errors, 5)
    for known in (300, 777):
        other = errors.copy()
        # At the close of bar `known` the outcome of the forecast 4 bars ago is still open.
        other[known - 4 :] = 1e6
        np.testing.assert_array_equal(ranges(other, 5)[:, : known + 1], whole[:, : known + 1])
        assert (ranges(other, 5)[:, known + 1 :] != whole[:, known + 1 :]).any()


def test_ranges_hold_what_they_promise() -> None:
    """Also with heavy tails, and also after the world has changed."""
    random = np.random.default_rng(3)
    errors = np.abs(random.standard_t(3, 20_000))
    errors[10_000:] *= np.exp(np.linspace(0, 10, 10_000))
    reach = ranges(errors, 1)
    judged = slice(1000, None)
    held = (errors <= reach)[:, judged].mean(axis=1)
    np.testing.assert_allclose(held, LEVELS, atol=0.005)
    assert (np.diff(reach[:, judged], axis=0) >= 0).all()
    # Without the adaptation the ranges stay behind the growing errors.
    still = (errors <= ranges(errors, 1, rate=0))[:, judged].mean(axis=1)
    assert (still[1:] < np.array(LEVELS[1:]) - 0.01).all()


def plain_chance(scores: Floats, rose: Floats, t: int) -> tuple[float, int]:
    known = [s for s in range(t) if not math.isnan(scores[s]) and not math.isnan(rose[s])]
    if len(known) < KNOWN or math.isnan(scores[t]):
        return math.nan, 0
    nearest = sorted(known, key=lambda s: (abs(scores[s] - scores[t]), -s))[:NEIGHBOURS]
    return float(np.mean([rose[s] for s in nearest])), len(nearest)


def test_the_chance_agrees_with_a_plain_version() -> None:
    random = np.random.default_rng(4)
    # Few different scores, so that ties are common.
    scores = np.round(random.random(900), 1)
    rose = (random.random(900) < 0.3 + 0.4 * scores).astype(np.float64)
    scores[:50], rose[random.random(900) < 0.05] = np.nan, np.nan
    share, low, high = chance_of_a_rise(scores, rose, 0.9)
    for t in range(0, 900, 7):
        expected, count = plain_chance(scores, rose, t)
        np.testing.assert_allclose(share[t], expected, rtol=1e-12)
        if count:
            interval = stats.binomtest(round(expected * count), count).proportion_ci(0.9, "wilson")
            np.testing.assert_allclose((low[t], high[t]), interval, rtol=1e-9)


def test_the_chance_is_right_where_the_scores_are_not() -> None:
    """A model that says 0.9 and 0.1 where 0.6 and 0.4 are true is corrected."""
    random = np.random.default_rng(5)
    scores = np.where(random.random(5000) < 0.5, 0.1, 0.9)
    rose = (random.random(5000) < np.where(scores > 0.5, 0.6, 0.4)).astype(np.float64)
    share, low, high = chance_of_a_rise(scores, rose, 0.9)
    assert abs(share[4000:][scores[4000:] == 0.9].mean() - 0.6) < 0.05
    assert abs(share[4000:][scores[4000:] == 0.1].mean() - 0.4) < 0.05
    sure = (low > 0.5) | (high < 0.5)
    assert sure[2000:].mean() > 0.9


def test_scores_without_meaning_rarely_give_an_opinion() -> None:
    sure = []
    for seed in range(40):
        random = np.random.default_rng([6, seed])
        rose = (random.random(1500) < 0.5).astype(np.float64)
        _, low, high = chance_of_a_rise(random.random(1500), rose, 0.9)
        sure.append(((low > 0.5) | (high < 0.5))[500:].mean())
    # The range of 90 % misses one half in a tenth of the cases, and not more.
    assert 0.05 < np.mean(sure) < 0.15


def test_impossible_settings_are_refused() -> None:
    values = np.ones(10)
    with pytest.raises(ValueError, match="level"):
        adaptive_reach(values, 1.0, 1)
    with pytest.raises(ValueError, match="horizon"):
        adaptive_reach(values, 0.9, 0)
    with pytest.raises(ValueError, match="neighbour"):
        chance_of_a_rise(values, values, 0.9, neighbours=0)
