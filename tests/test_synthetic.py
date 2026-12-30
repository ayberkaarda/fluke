import json
import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from fluke.data.bars import Bars, Market
from fluke.data.checks import Calendar, inspect
from fluke.data.nulls import block_bootstrap, permuted
from fluke.data.synthetic import (
    MAX_SHOCK,
    Garch,
    PlantedSignal,
    SignalKind,
    Weather,
    World,
    market,
)
from fluke.engine.run import UnauditedSignals
from fluke.strategies import Momentum
from tests.worlds import FREE, backtest, from_closes

LONG = 400_000
YEARS = LONG / 252


def world(weather: Weather, seed: int = 0, signal: PlantedSignal | None = None) -> Market:
    return market(World(weather=weather, bars=LONG, seed=seed, signal=signal))


def autocorrelation(values: np.ndarray) -> float:
    return float(np.corrcoef(values[1:], values[:-1])[0, 1])


@pytest.mark.parametrize("weather", list(Weather))
def test_a_world_without_signal_has_the_stated_moves_and_no_memory(weather: Weather) -> None:
    prices = world(weather)
    returns = prices.bars.returns()
    assert abs(returns.mean()) < 4 * 0.01 / math.sqrt(LONG)
    assert returns.std() == pytest.approx(0.01, rel=0.04)
    # Clusters widen the spread of this estimate, so the bound is wider than 4 / sqrt(n).
    assert abs(autocorrelation(returns)) < 0.015
    assert prices.truth is not None
    assert prices.truth.sharpe == 0
    assert prices.truth.signal is None


def test_every_weather_has_its_own_character() -> None:
    def kurtosis(values: np.ndarray) -> float:
        return float(np.mean((values - values.mean()) ** 4) / values.var() ** 2)

    returns = {weather: world(weather).bars.returns() for weather in Weather}
    calm = returns[Weather.RANDOM_WALK]
    assert kurtosis(calm) == pytest.approx(3, abs=0.1)
    assert abs(autocorrelation(calm**2)) < 0.01
    assert autocorrelation(returns[Weather.CLUSTERS] ** 2) > 0.1
    assert kurtosis(returns[Weather.HEAVY_TAILS]) > 6
    assert abs(autocorrelation(np.abs(returns[Weather.HEAVY_TAILS]))) < 0.01
    assert autocorrelation(np.abs(returns[Weather.REGIMES])) > 0.1


@pytest.mark.parametrize("weather", list(Weather))
@pytest.mark.parametrize("kind", list(SignalKind))
def test_who_follows_the_planted_signal_gets_the_stated_sharpe_ratio(
    weather: Weather, kind: SignalKind
) -> None:
    prices = world(
        weather,
        7,
        PlantedSignal(kind=kind, bars=1 if kind is SignalKind.HIDDEN else 20, sharpe=1.5),
    )
    truth = prices.truth
    assert truth is not None
    assert truth.signal is not None
    assert truth.sharpe == 1.5
    reached = backtest(prices, UnauditedSignals(truth.signal), FREE).metrics.sharpe[0]
    # The standard error of an annual ratio is about 1 / sqrt(years).
    assert reached == pytest.approx(1.5, abs=4 / math.sqrt(YEARS))


def test_a_rule_finds_planted_momentum_in_the_prices() -> None:
    planted = PlantedSignal(kind=SignalKind.MOMENTUM, bars=20, sharpe=2)
    prices = world(Weather.CLUSTERS, 1, planted)
    truth = prices.truth
    assert truth is not None
    assert truth.signal is not None
    read = Momentum((20,)).signals(prices.bars, 0, 1)[0]
    np.testing.assert_array_equal(read[20:], truth.signal[20:])


def test_a_planted_signal_leaves_the_noise_as_it_was() -> None:
    planted = PlantedSignal(kind=SignalKind.PERIODS, bars=5, sharpe=1)
    with_signal, without = (
        market(World(weather=Weather.RANDOM_WALK, bars=1000, seed=4, signal=signal))
        for signal in (planted, None)
    )
    truth = with_signal.truth
    assert truth is not None
    assert truth.signal is not None
    difference = with_signal.bars.returns() - without.bars.returns()
    expected = truth.signal[:-1] * 0.01 / math.sqrt(252)
    np.testing.assert_allclose(difference, expected, atol=1e-13)


@settings(max_examples=60, deadline=None)
@given(
    st.sampled_from(Weather),
    st.integers(2, 300),
    st.integers(0, 2**63 - 1),
    st.sampled_from([12.0, 252.0, 8766.0]),
    st.floats(0.0001, 0.02),
)
def test_a_world_is_repeatable_and_its_truth_describes_it(
    weather: Weather, bars: int, seed: int, bars_per_year: float, volatility: float
) -> None:
    settings = World(
        weather=weather, bars=bars, seed=seed, bars_per_year=bars_per_year, volatility=volatility
    )
    first = market(settings)
    assert first.truth is not None
    again = market(World.model_validate_json(first.truth.description))
    for name in ("time", "open", "high", "low", "close", "volume"):
        np.testing.assert_array_equal(getattr(first.bars, name), getattr(again.bars, name))
    assert len(first.bars) == bars


def test_the_first_prices_of_a_seed_stay_what_they_are() -> None:
    """Published studies name seeds. A change here changes all of them."""
    prices = market(World(weather=Weather.CLUSTERS, bars=5, seed=42))
    np.testing.assert_allclose(prices.bars.close, FIRST_CLOSES, rtol=1e-12)


FIRST_CLOSES = [
    100.0,
    100.57284870722279,
    101.54324878670367,
    101.52310185764817,
    100.37550462521668,
]


def test_refuses_worlds_that_cannot_be() -> None:
    with pytest.raises(ValueError, match="less than 1"):
        market(World(weather=Weather.CLUSTERS, bars=10, seed=0, garch=Garch(shock=0.5, memory=0.5)))
    strong = PlantedSignal(kind=SignalKind.HIDDEN, bars=1, sharpe=20)
    with pytest.raises(ValueError, match="too strong"):
        market(
            World(
                weather=Weather.RANDOM_WALK,
                bars=10,
                seed=0,
                volatility=0.05,
                bars_per_year=2,
                signal=strong,
            )
        )
    with pytest.raises(ValueError, match="longer than"):
        market(World(weather=Weather.RANDOM_WALK, bars=6000, seed=0, bars_per_year=1))
    assert MAX_SHOCK < 1


def test_a_permutation_keeps_every_return_and_destroys_the_signal() -> None:
    planted = PlantedSignal(kind=SignalKind.MOMENTUM, bars=1, sharpe=5)
    prices = market(World(weather=Weather.CLUSTERS, bars=50_000, seed=2, signal=planted))
    null = permuted(prices, 1)
    np.testing.assert_allclose(
        np.sort(null.bars.returns()), np.sort(prices.bars.returns()), atol=1e-13
    )
    rule = Momentum((1,))
    error = 1 / math.sqrt(50_000 / 252)
    assert backtest(prices, rule, FREE).metrics.sharpe[0] > 5 - 4 * error
    assert abs(backtest(null, rule, FREE).metrics.sharpe[0]) < 4 * error
    assert null.truth is not None
    assert null.truth.sharpe is None
    assert json.loads(null.truth.description)["from"] == prices.name


def test_blocks_come_from_the_market_in_their_order() -> None:
    prices = market(World(weather=Weather.REGIMES, bars=1000, seed=2))
    returns = prices.bars.returns()
    null = block_bootstrap(prices, 3, 50).bars.returns()
    assert len(null) == len(returns)
    for start in range(0, 999, 50):
        block = null[start : start + 50]
        begin = int(np.argmin(np.abs(returns - block[0])))
        expected = returns[(begin + np.arange(len(block))) % len(returns)]
        np.testing.assert_allclose(block, expected, atol=1e-13)


@settings(max_examples=60, deadline=None)
@given(st.integers(0, 1000), st.integers(1, 40))
def test_null_worlds_are_usable_and_repeatable(seed: int, block: int) -> None:
    prices = market(World(weather=Weather.HEAVY_TAILS, bars=500, seed=seed))
    for null, again in (
        (permuted(prices, seed), permuted(prices, seed)),
        (block_bootstrap(prices, seed, block), block_bootstrap(prices, seed, block)),
    ):  # Bars check that open and close lie between low and high.
        np.testing.assert_array_equal(null.bars.close, again.bars.close)
        np.testing.assert_array_equal(null.bars.time, prices.bars.time)
        assert not np.isnan(null.bars.open).any()


def test_null_worlds_do_not_invent_what_the_source_did_not_give() -> None:
    null = permuted(from_closes(*(100 + i % 7 for i in range(101))), 0)
    for name in ("open", "high", "low", "volume"):
        assert np.isnan(getattr(null.bars, name)).all()


@pytest.mark.parametrize("block", [0, 11])
def test_refuses_blocks_that_keep_too_much(block: int) -> None:
    prices = from_closes(*(100 + i % 7 for i in range(101)))
    assert len(block_bootstrap(prices, 0, 10).bars) == 101
    with pytest.raises(ValueError, match="1 to 10"):
        block_bootstrap(prices, 0, block)


def test_refuses_series_whose_last_returns_follow_from_the_others() -> None:
    prices = from_closes(*(100 + i % 7 for i in range(100)))
    for make in (permuted, lambda market, seed: block_bootstrap(market, seed, 1)):
        with pytest.raises(ValueError, match="at least 100 returns, not 99"):
            make(prices, 0)


def test_worlds_with_other_settings_have_other_names() -> None:
    settings = World(weather=Weather.CLUSTERS, bars=200, seed=1)
    changed = settings.model_copy(update={"bars": 201})
    prices = market(settings)
    assert prices.name == market(settings).name != market(changed).name
    assert block_bootstrap(prices, 1, 5).name != block_bootstrap(prices, 1, 6).name


def test_synthetic_days_are_workdays_without_gaps() -> None:
    prices = market(World(weather=Weather.RANDOM_WALK, bars=2520, seed=0)).bars
    assert isinstance(prices, Bars)
    assert np.is_busday(prices.time.astype("datetime64[D]")).all()
    assert inspect(prices, Calendar.WORKDAYS) == []
