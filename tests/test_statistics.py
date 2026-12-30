import itertools
import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from fluke.compiled import Floats
from fluke.honesty.dependence import (
    block_length,
    group_count,
    group_sums,
    student,
    student_quantile,
)
from fluke.honesty.overfitting import overfitting_probability
from fluke.honesty.reality import reality_check
from fluke.honesty.sharpe import (
    Record,
    average_correlation,
    effective_trials,
    expected_maximum,
    record,
    sharpe_ratios,
)
from fluke.honesty.verdict import Trials, luck_tests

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


def reality(returns: Floats, seed: int, groups: int = 64) -> float:
    """The p-value of the best row."""
    chosen = int(np.nanargmax(sharpe_ratios(returns)))
    return reality_check(group_sums(returns), chosen, groups, seed)


def persistent(random: np.random.Generator, rows: int, bars: int, memory: float) -> Floats:
    """Returns around 0 of which each keeps a part of the one before."""
    values = random.standard_normal((rows, bars))
    values[:, 0] /= math.sqrt(1 - memory**2)
    for t in range(1, bars):
        values[:, t] += memory * values[:, t - 1]
    return values


def test_the_reality_check_agrees_with_theory_for_independent_variants() -> None:
    for seed in range(8):
        returns = noise(50, 2000, seed)
        sums = group_sums(returns)
        ratios = sums.mean(axis=1) / sums.std(axis=1, ddof=1) * 8
        chosen = int(np.argmax(ratios))
        exact = 1 - student(ratios[chosen], 63) ** 50
        assert reality_check(sums, chosen, 64, seed) == pytest.approx(exact, abs=0.06)


def test_the_reality_check_agrees_with_a_plain_bootstrap() -> None:
    """Romano and Wolf (2005), equation 11: every resample has its own standard error."""
    sums = group_sums(noise(20, 640, 5))  # More than one chunk of variants.
    ratios = sharpe_ratios(sums)
    chosen = int(np.argmax(ratios))
    centred = sums - sums.mean(axis=1, keepdims=True)
    draws = np.random.default_rng(9).multinomial(64, np.full(64, 1 / 64), 200)
    above: int = 0
    for counts in draws:
        resample = centred[:, np.repeat(np.arange(64), counts)]
        above += int(sharpe_ratios(resample).max() >= ratios[chosen])
    assert reality_check(sums, chosen, 64, 9, resamples=200) == (above + 1) / 201


def test_related_variants_count_less_in_the_reality_check() -> None:
    """A hundred copies are one trial."""
    one = noise(1, 1000, 4) + 0.001
    copies = np.repeat(one, 100, axis=0)
    assert reality(copies, 1) == reality(one, 1)
    others = np.vstack([one, noise(99, 1000, 5)])
    assert reality(others, 1) > 3 * reality(one, 1)


def test_nothing_that_is_added_makes_the_reality_check_milder() -> None:
    """So nobody can water down the trials after having seen the best one."""
    one = noise(1, 1000, 4) + 0.0007
    found = [group_sums(one)]
    before = reality_check(found[0], 0, 64, 1)
    scaled = one * np.linspace(0.01, 1, 900)[:, None]
    for more in (scaled, noise(50, 1000, 5), -one, noise(300, 1000, 6) - 0.001):
        found.append(group_sums(more))
        value = reality_check(np.vstack(found), 0, 64, 1)
        assert value >= before
        before = value


def test_the_reality_check_refuses_what_it_cannot_use() -> None:
    """A row that never varies is no rival, and nothing about it can be the largest."""
    luck = group_sums(noise(1, 640, 3))
    steady = np.ones((1, 64))
    assert reality_check(np.vstack([luck, steady]), 0, 64, 0) == reality_check(luck, 0, 64, 0)
    with pytest.raises(ValueError, match="do not vary"):
        reality_check(np.vstack([luck, steady]), 1, 64, 0)
    with pytest.raises(ValueError, match="finite"):
        reality_check(np.vstack([luck, steady * np.nan]), 0, 64, 0)


@pytest.mark.parametrize("freedom", [1, 2, 7, 15, 31, 63])
def test_the_distribution_of_student(freedom: int) -> None:
    for value in (-50.0, -2.5, -0.3, 0.0, 0.7, 1.9, 6.0, math.inf):
        assert student(value, freedom) == pytest.approx(stats.t.cdf(value, freedom), abs=1e-13)
    assert student_quantile(0.95, freedom) == pytest.approx(stats.t.ppf(0.95, freedom))


def test_the_block_length_against_the_true_one() -> None:
    """Politis and White (2004), equation 14, for returns that keep a known part of the last one.

    The sums over all lags are 2a / (1 - a)^2 times and (1 + a) / (1 - a) times the variance.
    """
    random = np.random.default_rng(0)
    for memory in (0.3, 0.7):
        slope = 2 * memory / (1 - memory) ** 2
        spectrum = (1 + memory) / (1 - memory)
        true = (1.5 * slope**2 / spectrum**2 * 5000) ** (1 / 3)
        found = [block_length(row) for row in persistent(random, 200, 5000, memory)]
        assert np.median(found) == pytest.approx(true, rel=0.1)
    assert np.median([block_length(row) for row in noise(200, 5000)]) < 5
    assert block_length(np.ones(100)) == 1


def test_groups_get_longer_with_dependence() -> None:
    random = np.random.default_rng(1)
    counts = [
        np.mean([group_count(row) for row in persistent(random, 40, 2500, memory)])
        for memory in (0.0, 0.7, 0.95)
    ]
    assert counts[0] == 64
    assert counts[0] > counts[1] > counts[2] >= 8


def test_five_signs_are_no_evidence() -> None:
    """A hundred bars at 1 % each time, and five fair coins for the signs: the exact chance of at
    least four times up is 6 in 32, however many bars there are.
    """
    random = np.random.default_rng(0)
    for signs in ((1, 1, 1, 1, -1), (1, 1, 1, -1, 1)):
        returns = np.repeat(signs, 100) * 0.01 + random.normal(0, 1e-4, 500)
        tests = luck_tests(returns[None, :], 0)
        assert tests.deflated > 0.05
        assert tests.reality > 0.05


@pytest.mark.parametrize("memory", [0.3, 0.9])
def test_persistent_returns_do_not_pass_for_an_edge(memory: float) -> None:
    """Without the groups the first test would be wrong in 13 % and 40 % of these cases."""
    random = np.random.default_rng(2)
    wrong = np.zeros(2)
    for seed, row in enumerate(persistent(random, 600, 1250, memory)):
        tests = luck_tests(row[None, :], seed)
        wrong += [tests.deflated <= 0.05, tests.reality <= 0.05]
    # The groups are not quite independent, so 6 % are allowed here. The study has the exact rates.
    assert wrong.max() <= stats.binom.ppf(1 - 1e-4, 600, 0.06)


def test_the_error_with_groups_is_the_spread_over_many_samples() -> None:
    random = np.random.default_rng(4)
    draws = persistent(random, 3000, 1250, 0.6) + 0.1
    spread = sharpe_ratios(draws).std()
    found = [record(row) for row in draws[:300]]
    assert np.mean([one.group_error for one in found]) == pytest.approx(spread, rel=0.1)
    assert np.mean([one.error for one in found]) < 0.6 * spread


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
    returns[-1] = np.where(np.arange(bars) % 2, 0.5, -0.4)  # Ties in the training part, too.
    returns[0, : bars // 2] = returns[-1, : bars // 2]
    length = bars // 6
    used = returns[:, bars - 6 * length :]
    behind = []
    for choice in itertools.combinations(range(6), 3):
        training = np.isin(np.arange(6 * length) // length, choice)
        inside, outside = (np.nan_to_num(sharpe_ratios(used[:, s])) for s in (training, ~training))
        late = []
        for best in np.flatnonzero(inside >= inside.max() - 1e-9):
            less = np.sum(outside < outside[best] - 1e-9)
            equal = np.sum(np.abs(outside - outside[best]) <= 1e-9)
            rank = less + (equal + 1) / 2
            logit = math.log(rank / (variants + 1) / (1 - rank / (variants + 1)))
            late.append(logit <= 1e-12)
        behind.append(np.mean(late))
    assert overfitting_probability(returns, 6) == pytest.approx(np.mean(behind))


def test_the_order_of_the_variants_does_not_matter_for_overfitting() -> None:
    """Two variants share the first place in the training part, and differ in the other one."""
    good, bad, middle = [2.0, 1.0], [-1.0, -2.0], [0.5, -0.4]
    rows = [good + good + bad + bad, good * 4, middle * 4]
    # Only the split that trains on blocks 1 and 2 has the tie. There one of the two falls behind.
    for order in itertools.permutations(rows):
        assert overfitting_probability(np.array(order), 4) == pytest.approx(0.5 / 6)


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
    # If only the best one is handed in, the ledger still has the others.
    study = Trials(group_sums(returns), sharpe_ratios(returns), tests.variant, 199)
    hidden = luck_tests(returns[tests.variant : tests.variant + 1], 0, study=study)
    assert hidden.reality == tests.reality
    assert hidden.deflated > 0.2
    # Of trials in other markets only the number counts.
    study = Trials(study.sums[[tests.variant]], study.ratios[[tests.variant]], 0, 199, 200)
    elsewhere = luck_tests(returns[tests.variant : tests.variant + 1], 0, study=study)
    assert elsewhere.effective_trials == pytest.approx(200)
    assert elsewhere.deflated > 0.2
    assert elsewhere.reality == pytest.approx(min(1, alone.reality * 200))


def test_copies_of_a_trial_change_nothing() -> None:
    """Neither the same signals again nor the same position in another size is another trial."""
    returns = noise(12, 1000, 1)
    tests = luck_tests(returns, 0)
    best = returns[tests.variant]
    for copies in (np.tile(best, (99, 1)), best * np.linspace(0.1, 0.99, 99)[:, None]):
        again = luck_tests(np.vstack([returns, copies]), 0)
        assert again.effective_trials == pytest.approx(tests.effective_trials)
        assert again.expected_maximum == pytest.approx(tests.expected_maximum)
        assert again.reality == tests.reality
        assert again.overfitting == tests.overfitting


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


def test_a_steady_variant_is_no_rival() -> None:
    """The same return in every bar has no Sharpe ratio, so it is neither chosen nor compared."""
    luck = noise(3, 1001)  # Groups of 15 and of 16 bars, so that even steady returns differ.
    alone = luck_tests(luck, 0)
    tests = luck_tests(np.vstack([np.full(1001, 0.01), luck]), 0)
    assert tests.variant == alone.variant + 1
    assert tests.reality == alone.reality


def test_a_variant_that_does_nothing_counts_but_never_wins() -> None:
    returns = np.vstack([np.zeros((5, 600)), noise(5, 600) - 0.001])
    tests = luck_tests(returns, 0)
    assert tests.variant >= 5
    assert tests.effective_trials > 5, "all that do nothing are one trial"
