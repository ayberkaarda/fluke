import lightgbm as lgb
import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from fluke.compiled import Floats
from fluke.data.synthetic import Weather, World, market
from fluke.models.direction import rises
from fluke.models.features import WARM_UP, features
from fluke.models.learners import SETTINGS
from fluke.models.volatility import next_squares
from fluke.validate import Split, forward_folds, purged_folds, shuffled_folds, walk_forward


def label(bar: int, horizon: int) -> set[int]:
    """The returns that the label of a bar is made of."""
    return set(range(bar + 1, bar + horizon + 1))


def inputs(bar: int, look_back: int) -> set[int]:
    """The returns that the inputs of a bar are made of."""
    return set(range(bar - look_back + 1, bar + 1))


@given(
    st.integers(2, 80), st.integers(2, 6), st.integers(1, 12), st.integers(0, 9), st.integers(0, 9)
)
def test_purged_folds_are_exactly_what_they_say(
    bars: int, folds: int, horizon: int, look_back: int, embargo: int
) -> None:
    folds = min(folds, bars)
    splits = purged_folds(bars, folds, horizon=horizon, look_back=look_back, embargo=embargo)
    assert np.concatenate([split.test for split in splits]).tolist() == list(range(bars))
    for split in splits:
        tested = set[int]().union(*(label(bar, horizon) for bar in split.test.tolist()))
        # Counted by hand: the last bar whose inputs contain a tested return, and so many more.
        last = max(bar for bar in range(500) if inputs(bar, look_back) & tested or bar in tested)
        first_free = last if look_back == 0 else last + 1
        expected = [
            bar
            for bar in range(bars)
            if not label(bar, horizon) & tested
            and not (bar > split.test[-1] and inputs(bar, look_back) & tested)
            and not first_free <= bar < first_free + embargo
        ]
        assert split.train.tolist() == expected


@given(st.integers(30, 90), st.integers(1, 30), st.integers(1, 12), st.integers(0, 9))
def test_a_walk_learns_only_from_known_labels(
    bars: int, step: int, horizon: int, embargo: int
) -> None:
    splits = list(walk_forward(bars, start=25, step=step, horizon=horizon, embargo=embargo))
    assert np.concatenate([split.test for split in splits]).tolist() == list(range(25, bars))
    for split in splits:
        first = int(split.test[0])
        # The last label that was learned from ended exactly `embargo` bars before the test.
        assert max(label(int(split.train[-1]), horizon)) == first - embargo
        assert split.train.tolist() == list(range(len(split.train)))


def test_a_tested_return_changes_nothing_that_was_learned_from() -> None:
    """Neither a label nor a feature, in folds as they choose the number of trees."""
    bars = market(World(weather=Weather.CLUSTERS, bars=1000, seed=5)).bars
    values, labels = features(bars), next_squares(bars, 5)
    for split in forward_folds(900, 5, horizon=5, embargo=5):
        close = np.array(bars.close)
        close[split.test[0] + 1 :] *= np.linspace(2, 3, len(close) - split.test[0] - 1)
        other = type(bars).from_closes(bars.time, close)
        learned = split.train
        np.testing.assert_array_equal(features(other)[learned], values[learned])
        np.testing.assert_array_equal(next_squares(other, 5)[learned], labels[learned])
        assert (next_squares(other, 5)[split.test] != labels[split.test]).all()


def test_folds_that_look_back_too_little_would_learn_tested_returns() -> None:
    """The case of the review: a feature of 66 returns right after the tested block."""
    for look_back, clean in ((0, False), (66, True)):
        split = purged_folds(1000, 5, horizon=5, look_back=look_back, embargo=5)[1]
        tested = set[int]().union(*(label(bar, 5) for bar in split.test.tolist()))
        later = split.train[split.train > split.test[-1]].tolist()
        assert (not any(inputs(bar, 66) & tested for bar in later)) is clean


@given(st.integers(40, 300), st.integers(1, 6), st.integers(1, 9), st.integers(0, 9))
def test_forward_folds_are_exactly_what_they_say(
    bars: int, folds: int, horizon: int, embargo: int
) -> None:
    splits = forward_folds(bars, folds, horizon=horizon, embargo=embargo)
    tested = np.concatenate([split.test for split in splits]).tolist()
    assert tested == list(range(bars // 2, bars))
    for split in splits:
        assert max(label(int(split.train[-1]), horizon)) == split.test[0] - embargo
        assert split.train.tolist() == list(range(len(split.train)))


def test_impossible_splits_are_refused() -> None:
    for folds in (1, 11):
        with pytest.raises(ValueError, match="folds"):
            purged_folds(10, folds, horizon=1, look_back=0, embargo=0)
        with pytest.raises(ValueError, match="folds"):
            shuffled_folds(10, folds, 0)
    with pytest.raises(ValueError, match="horizon"):
        purged_folds(10, 2, horizon=0, look_back=0, embargo=0)
    with pytest.raises(ValueError, match="too few"):
        forward_folds(10, 2, horizon=5, embargo=1)
    with pytest.raises(ValueError, match="look back"):
        purged_folds(10, 2, horizon=1, look_back=-1, embargo=0)
    with pytest.raises(ValueError, match="walk"):
        list(walk_forward(10, start=2, step=1, horizon=2, embargo=1))


def right(splits: list[Split], values: Floats, labels: Floats) -> float:
    """The share of right answers of boosted trees."""
    good = []
    for split in splits:
        settings = SETTINGS | {"objective": "binary"}
        model = lgb.train(settings, lgb.Dataset(values[split.train], labels[split.train]), 100)
        said = np.asarray(model.predict(values[split.test]))
        good.append((said > 0.5) == (labels[split.test] > 0.5))
    return float(np.concatenate(good).mean())


def test_shuffled_folds_report_skill_where_there_is_none() -> None:
    """The label is the direction over 20 bars of a random walk, so neighbours share most of it."""
    shuffled, purged = [], []
    for seed in range(6):
        bars = market(World(weather=Weather.RANDOM_WALK, bars=2000, seed=seed)).bars
        labels = (bars.close[20:] > bars.close[:-20]).astype(np.float64)[WARM_UP:]
        values = features(bars)[WARM_UP:-20]
        count = len(labels)
        shuffled.append(right(shuffled_folds(count, 5, seed), values, labels))
        purged.append(
            right(purged_folds(count, 5, horizon=20, look_back=WARM_UP, embargo=20), values, labels)
        )
    assert np.mean(shuffled) > 0.58
    assert np.mean(purged) < 0.52


def test_the_embargo_removes_what_purging_leaves() -> None:
    """The chance of a label drifts slowly, and the only feature is the time.

    A bar right behind the block knows the drift of its end, although no return is shared.
    """
    found = {}
    for embargo in (0, 60):
        good = []
        for seed in range(20):
            random = np.random.default_rng(seed)
            drift = np.zeros(2000)
            for t in range(1, len(drift)):
                drift[t] = 0.97 * drift[t - 1] + random.standard_normal()
            labels = drift > 0
            for split in purged_folds(2000, 20, horizon=1, look_back=0, embargo=embargo):
                after = split.train[split.train > split.test[-1]]
                if len(after):
                    good.append(labels[after[0]] == labels[split.test[-1]])
        found[embargo] = np.mean(good)
    assert found[0] > 0.8
    assert found[60] < 0.65


def test_rises_skip_bars_without_a_move() -> None:
    bars = market(World(weather=Weather.RANDOM_WALK, bars=5, seed=0)).bars
    still = type(bars).from_closes(bars.time, np.array([1.0, 2.0, 2.0, 1.0, 3.0]))
    np.testing.assert_array_equal(rises(still), [1, np.nan, 0, 1, np.nan])
