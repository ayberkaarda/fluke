import itertools
import math
from statistics import NormalDist

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fluke.compiled import Floats
from fluke.honesty.overfitting import overfitting_probability
from fluke.honesty.reality import _blocks, block_length, reality_check
from fluke.honesty.sharpe import (
    Record,
    average_correlation,
    effective_trials,
    expected_maximum,
    record,
    sharpe_ratios,
)
from fluke.honesty.verdict import luck_tests

YEAR = 250


def noise(variants: int, bars: int, seed: int = 0) -> Floats:
    return np.random.default_rng(seed).standard_normal((variants, bars)) * 0.01


def test_the_worked_example_of_the_deflated_sharpe_ratio() -> None:
    """Bailey and Lopez de Prado (2014), "A numerical example"."""
    deviation = math.sqrt(0.5 / YEAR)
    odd = Record(sharpe=2.5 / math.sqrt(YEAR), bars=1250, skew=-3, kurtosis=10)
    assert expected_maximum(100, deviation) == pytest.approx(0.1132, abs=5e-5)
    deflated = odd.probability_above(expected_maximum(100, deviation))
    assert deflated == pytest.approx(0.9004, abs=5e-5)
    assert odd.probability_above(expected_maximum(46, deviation)) == pytest.approx(0.9505, abs=5e-5)
    normal = Record(sharpe=odd.sharpe, bars=1250, skew=0, kurtosis=3)
    after = normal.probability_above(expected_maximum(88, deviation))
    assert after == pytest.approx(0.9505, abs=5e-5)


def test_the_worked_example_of_the_probabilistic_sharpe_ratio() -> None:
    """Bailey and Lopez de Prado (2012), section 3: two years of monthly returns."""
    assert Record(0.458, 24, 0, 3).probability_above(0) == pytest.approx(0.982, abs=5e-4)
    assert Record(0.458, 24, -2.448, 10.164).probability_above(0) == pytest.approx(0.913, abs=5e-4)
    # The printed ratio is rounded to 3 digits, which moves this one by up to 0.0004.
    assert Record(0.458, 36, -2.448, 10.164).probability_above(0) == pytest.approx(0.953, abs=9e-4)


def test_moments_follow_their_definitions() -> None:
    returns = np.array([1.0, 2.0, 2.0, 7.0])  # Mean 3, squared distances 4, 1, 1, 16.
    found = record(returns)
    assert found.sharpe == pytest.approx(3 / math.sqrt(22 / 3))
    assert found.skew == pytest.approx((-8 - 1 - 1 + 64) / 4 / 5.5**1.5)
    assert found.kurtosis == pytest.approx((16 + 1 + 1 + 256) / 4 / 5.5**2)
    assert sharpe_ratios(np.vstack([returns, np.ones(4)]))[0] == found.sharpe
    assert math.isnan(sharpe_ratios(np.ones((1, 4)))[0])
    with pytest.raises(ValueError, match="do not vary"):
        record(np.ones(4))


@pytest.mark.parametrize("skewed", [False, True])
def test_the_standard_error_is_the_spread_over_many_samples(skewed: bool) -> None:
    random = np.random.default_rng(3)
    size = (20_000, 1000)
    # An exponential distribution less 0.8 has a ratio of 0.2, a skew of 2 and a kurtosis of 9.
    draws = random.exponential(size=size) - 0.8 if skewed else random.standard_normal(size) + 0.2
    spread = sharpe_ratios(draws).std()
    expected = Record(0.2, 1000, 2 if skewed else 0, 9 if skewed else 3).error
    assert spread == pytest.approx(expected, rel=0.03)


@pytest.mark.parametrize("trials", [10, 100, 1000])
def test_the_expected_maximum_is_the_mean_of_the_best(trials: int) -> None:
    best = np.random.default_rng(trials).standard_normal((4000, trials)).max(axis=1)
    assert expected_maximum(trials, 1.0) == pytest.approx(best.mean(), abs=0.05)
    assert expected_maximum(trials, 0.02) == pytest.approx(0.02 * expected_maximum(trials, 1))


def test_one_trial_needs_no_correction() -> None:
    assert expected_maximum(1, 1) == 0
    assert expected_maximum(1.01, 1) == 0
    assert expected_maximum(0.5, 1) == 0


def test_average_correlation_is_the_mean_over_all_pairs() -> None:
    returns = noise(6, 300) + np.random.default_rng(1).standard_normal(300) * 0.01
    table: Floats = np.asarray(np.corrcoef(returns))
    mean = np.mean(table[np.triu_indices(6, 1)])
    assert average_correlation(returns) == pytest.approx(mean, abs=1e-12)
    assert average_correlation(returns[:1]) == 0


def test_effective_trials_between_one_and_all() -> None:
    """Equation 9 of the paper, with its two ends."""
    assert effective_trials(100, 1) == 1
    assert effective_trials(100, 0) == 100
    assert effective_trials(100, 0.3) == pytest.approx(0.3 + 0.7 * 100)
    assert effective_trials(100, -0.01) == 100, "opposites are not more than independent"


def test_the_reality_check_agrees_with_theory_for_independent_variants() -> None:
    for seed in range(8):
        returns = noise(50, 2000, seed)
        best = sharpe_ratios(returns).max() * math.sqrt(2000)
        exact = 1 - NormalDist().cdf(best) ** 50
        assert reality_check(returns, seed) == pytest.approx(exact, abs=0.05)


def test_the_reality_check_agrees_with_a_plain_bootstrap() -> None:
    returns = noise(70, 60, 5)  # More than one chunk of variants.
    starts, ends, first = _blocks(60, 9, 200)
    observed = sharpe_ratios(returns).max()
    centred = returns - returns.mean(axis=1, keepdims=True)
    above: int = 0
    for r in range(200):
        parts = [np.arange(starts[i], ends[i]) for i in range(first[r], first[r + 1])]
        chosen = np.concatenate(parts)
        assert len(chosen) == 60
        above += int(sharpe_ratios(centred[:, chosen]).max() >= observed)
    assert reality_check(returns, 9, resamples=200) == (above + 1) / 201


def test_blocks_have_the_stated_mean_length_and_use_all_bars() -> None:
    starts, ends, _ = _blocks(1000, 0, 2000)
    # Blocks that go around the end count twice, and the last one of each resample is cut.
    assert np.mean(ends - starts) == pytest.approx(block_length(1000), rel=0.05)
    used = np.zeros(1001)
    np.add.at(used, starts, 1)
    np.add.at(used, ends, -1)
    usage = np.cumsum(used)[:1000] / 2000
    assert usage.mean() == pytest.approx(1)
    assert np.abs(usage - 1).max() < 0.25


def test_related_variants_count_less_in_the_reality_check() -> None:
    """A hundred copies are one trial."""
    one = noise(1, 1000, 4) + 0.001
    copies = np.repeat(one, 100, axis=0)
    assert reality_check(copies, 1) == reality_check(one, 1)
    others = np.vstack([one, noise(99, 1000, 5)])
    assert reality_check(others, 1) > 3 * reality_check(one, 1)


def test_overfitting_on_a_small_table() -> None:
    """Four blocks of two bars, three variants; the six splits are worked out by hand."""
    good, bad = [2.0, 1.0], [-1.0, -2.0]
    returns = np.array([good + good + bad + bad, bad + bad + good + good, [0.5, -0.4] * 4])
    # Training on blocks 1 and 2 takes variant 1, which is last in 3 and 4, and the other way
    # round. In the four mixed splits variants 1 and 2 earn 0 in both halves, so that variant 3
    # is the best in both.
    assert overfitting_probability(returns, 4) == pytest.approx(2 / 6)


@settings(max_examples=40, deadline=None)
@given(st.integers(2, 12), st.integers(12, 40), st.integers(0, 1000))
def test_overfitting_agrees_with_a_plain_version(variants: int, bars: int, seed: int) -> None:
    returns = noise(variants, bars, seed)
    returns[1] = returns[0]  # A tie in every split.
    length = bars // 6
    used = returns[:, bars - 6 * length :]
    behind = []
    for choice in itertools.combinations(range(6), 3):
        training = np.isin(np.arange(6 * length) // length, choice)
        inside, outside = (np.nan_to_num(sharpe_ratios(used[:, s])) for s in (training, ~training))
        best = int(np.argmax(inside))
        less = np.sum(outside < outside[best])
        equal = np.sum(outside == outside[best])
        rank = less + (equal + 1) / 2
        logit = math.log(rank / (variants + 1) / (1 - rank / (variants + 1)))
        behind.append(logit <= 1e-12)
    assert overfitting_probability(returns, 6) == pytest.approx(np.mean(behind))


def test_overfitting_for_luck_and_for_skill() -> None:
    luck = [overfitting_probability(noise(50, 800, seed)) for seed in range(30)]
    assert 0.4 < np.mean(luck) < 0.75
    skill = noise(50, 800)
    skill[7] += 0.003
    assert overfitting_probability(skill) < 0.01


def test_the_statistics_do_not_depend_on_threads() -> None:
    returns = noise(200, 1000, 2)
    assert luck_tests(returns, 3, threads=1) == luck_tests(returns, 3, threads=12)


def test_all_trials_count_and_not_only_the_best() -> None:
    """The best of 200 coins looks good on its own. Counting them takes that away."""
    returns = noise(200, 1000, 6)
    tests = luck_tests(returns, 0)
    alone = luck_tests(returns[tests.variant : tests.variant + 1], 0)
    assert alone.deflated < 0.01
    assert alone.reality < 0.01
    assert alone.overfitting is None
    assert tests.deflated > 0.2
    assert tests.reality > 0.2
    # If only the best one is handed in, the ledger still knows that there were 200.
    hidden = luck_tests(returns[tests.variant : tests.variant + 1], 0, share=1 / 200)
    assert hidden.effective_trials == pytest.approx(200)
    assert hidden.deflated > 0.2
    assert hidden.reality == pytest.approx(min(1, alone.reality * 200))


def test_crashes_make_a_ratio_less_certain() -> None:
    """The same mean and deviation, but rare large losses instead of a normal distribution."""
    random = np.random.default_rng(1)
    crashes = np.where(random.random(1000) < 0.01, -10.0, 0.1) + random.normal(0, 0.1, 1000)
    normal = random.standard_normal(1000)
    ratio = 0.055
    odd, even = (record((x - x.mean()) / x.std(ddof=1) + ratio) for x in (crashes, normal))
    assert odd.sharpe == pytest.approx(even.sharpe)
    assert odd.skew < -5
    assert odd.error > 1.1 * even.error
    tests = luck_tests(((crashes - crashes.mean()) / crashes.std(ddof=1) + ratio)[None, :], 0)
    assert tests.deflated == pytest.approx(1 - odd.probability_above(0))


def test_a_variant_that_does_nothing_counts_but_never_wins() -> None:
    returns = np.vstack([np.zeros((5, 600)), noise(5, 600) - 0.001])
    tests = luck_tests(returns, 0)
    assert tests.variant >= 5
    assert tests.effective_trials > 9
