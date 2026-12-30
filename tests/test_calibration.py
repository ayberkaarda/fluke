import math
from itertools import product

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from fluke.compiled import Floats
from fluke.models.calibration import (
    KNOWN,
    LEVELS,
    NEIGHBOURS,
    RATE,
    chance_of_a_rise,
    ranges,
)


def plain_ranges(errors: Floats, horizon: int) -> Floats:
    """The same rule, computed anew at each bar from the whole past."""
    n = len(errors)
    reach = np.full((len(LEVELS), n), np.nan)
    for t in range(n):
        done = [s for s in range(max(t - horizon + 1, 0)) if not math.isnan(errors[s])]
        if len(done) < KNOWN:
            continue
        first = sorted(errors[done[:KNOWN]])
        for i, level in enumerate(LEVELS):
            place = math.ceil((KNOWN + 1) * level - 1e-9)
            given = [s for s in done if not math.isnan(reach[i, s])]
            missed = sum(float(errors[s] > reach[i, s]) for s in given)
            wanted = first[place - 1] + RATE * (missed - len(given) * (1 - level))
            reach[i, t] = wanted if i == 0 else max(wanted, reach[i - 1, t])
    return reach


@pytest.mark.parametrize("horizon", [1, 5])
def test_the_ranges_agree_with_a_plain_version(horizon: int) -> None:
    random = np.random.default_rng(1)
    errors = np.abs(random.standard_normal(700)) * np.repeat([1.0, 3.0, 0.2, 1.0], 175)
    errors[:40] = np.nan
    found = ranges(errors, horizon)
    np.testing.assert_allclose(found, plain_ranges(errors, horizon), rtol=1e-10)
    assert np.isnan(found[:, : 40 + KNOWN + horizon - 1]).all()
    assert not np.isnan(found[:, 40 + KNOWN + horizon - 1 :]).any()


def test_the_ranges_use_no_error_that_is_not_known_yet() -> None:
    random = np.random.default_rng(2)
    errors = np.abs(random.standard_normal(1000))
    whole = ranges(errors, 5)
    for known in (300, 777):
        other = errors.copy()
        # At the close of bar `known` the outcome of the forecast 4 bars ago is still open.
        other[known - 4 :] = 1e6
        np.testing.assert_array_equal(ranges(other, 5)[:, : known + 1], whole[:, : known + 1])
        assert (ranges(other, 5)[:, known + 1 :] != whole[:, known + 1 :]).any()


@given(
    st.lists(st.sampled_from([0.0, 0.1, 1.0, 1.7, 5.0]), min_size=300, max_size=900),
    st.integers(1, 9),
)
@settings(max_examples=60, deadline=None)
def test_the_guarantee_holds_whatever_the_errors_are(errors: list[float], horizon: int) -> None:
    """For the ranges as they were given and errors of at most 5, and a large rate."""
    came, rate = np.array(errors), 0.5
    reach = ranges(came, horizon, rate=rate)
    given = slice(KNOWN + horizon - 1, len(came))
    # At most the largest error and the steps before outcomes are known, and those still open.
    most = 5 / rate + 2 * horizon
    for level, row in zip(LEVELS, reach, strict=True):
        surplus = float(((came > row)[given] - (1 - level)).sum())
        assert surplus <= most
        # A higher level can hold more than it promises, as it is never smaller than a lower one.
        assert level > LEVELS[0] or surplus >= -most
    assert (np.diff(reach[:, given], axis=0) >= 0).all()


def test_errors_that_are_all_the_same_are_not_held_for_ever() -> None:
    """The first case of the review: with errors of 0, a range that never falls holds them all."""
    zeros = np.zeros(20_000)
    held = (zeros <= ranges(zeros, 5))[:, 1000:].mean(axis=1)
    np.testing.assert_allclose(held[0], LEVELS[0], atol=0.005)
    assert (held <= 0.96).all()


def test_errors_that_grow_are_caught_up_with() -> None:
    """The second case of the review. The ranges held nothing there."""
    growing = np.linspace(1, 20, 40_000)
    held = (growing <= ranges(growing, 1))[:, 1000:].mean(axis=1)
    # The misses have to pay for the rise of 19.
    np.testing.assert_allclose(held, np.array(LEVELS) - 19 / RATE / 40_000, atol=0.005)


def test_ranges_hold_what_they_promise() -> None:
    """Also with heavy tails, and also after the world has changed."""
    random = np.random.default_rng(3)
    errors = np.abs(random.standard_t(3, 20_000))
    errors[10_000:] *= np.linspace(1, 5, 10_000)
    judged = slice(1000, None)
    held = (errors <= ranges(errors, 1))[:, judged].mean(axis=1)
    np.testing.assert_allclose(held, LEVELS, atol=0.04)
    # Without the steps the ranges stay as they were at the start.
    still = (errors <= ranges(errors, 1, rate=0))[:, judged].mean(axis=1)
    assert (still < held - 0.02).all()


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


def test_the_threshold_is_no_error_rate_if_outcomes_depend_on_each_other() -> None:
    """The limit that the review found: eight blocks of 50 equal signs, and any split but 4 to 4."""
    spoken = []
    for signs in product((0.0, 1.0), repeat=8):
        rose = np.append(np.repeat(signs, 50), np.nan)
        _, low, high = chance_of_a_rise(np.ones(401), rose, 0.9)
        spoken.append(low[-1] > 0.5 or high[-1] < 0.5)
    assert np.mean(spoken) == pytest.approx(1 - math.comb(8, 4) / 2**8)


def test_impossible_settings_are_refused() -> None:
    values = np.ones(10)
    with pytest.raises(ValueError, match="horizon"):
        ranges(values, 0)
    with pytest.raises(ValueError, match="neighbour"):
        chance_of_a_rise(values, values, 0.9, neighbours=0)
