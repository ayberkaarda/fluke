import math
from dataclasses import fields
from fractions import Fraction as F  # noqa: N817
from itertools import pairwise

import numba
import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

import fluke.engine
from fluke.compiled import Floats
from fluke.data.bars import MAX_MOVE, MAX_PRICE, MIN_PRICE, Bars, Market
from fluke.data.synthetic import Weather, World, market
from fluke.engine import Audit, CostModel, Metrics, StrategyError
from fluke.engine.run import UnauditedSignals
from fluke.strategies import Momentum
from tests.plain_engine import PlainResult, plain_backtest
from tests.worlds import COSTS, FREE, backtest, from_closes

steps = st.one_of(st.floats(-0.6, 1.5), st.sampled_from([-0.99, 0.0, 1e-9, 900.0]))
positions = st.one_of(st.sampled_from([-1.0, 0.0, 1.0]), st.floats(-1, 1))
costs = st.builds(
    CostModel, fee=st.floats(0, 0.1), spread=st.floats(0, 0.1), slippage=st.floats(0, 2)
)


@st.composite
def cases(draw: st.DrawFn, least: int = 2) -> tuple[Market, Floats]:
    n = draw(st.integers(least, 60))
    moves = draw(st.lists(steps, min_size=n - 1, max_size=n - 1))
    signal = draw(st.lists(positions, min_size=n, max_size=n))
    close = 100 * np.cumprod([1.0, *(1 + move for move in moves)])
    return from_closes(*close), np.array(signal)


def sharpe_error(plain: PlainResult, close: list[float], bars_per_year: float) -> float:
    """How far a Sharpe ratio may be off if every return is rounded once, as in the fast engine.

    A return is a ratio of prices less 1, so its error is a part of the ratio and not of the
    return. With an error e of each return, the ratio m / s moves by about e / s, because the mean
    m is off, and by |m / s| * e / s, because the deviation s is off. Both grow without a limit if
    the returns hardly vary.
    """
    largest = max(1.0, *(new / old for old, new in pairwise(close)))
    error = 1e-15 * largest  # A few times the rounding of a double, 1.1e-16.
    deviation = plain.annual_volatility / math.sqrt(bars_per_year)
    return error / deviation * (math.sqrt(bars_per_year) + abs(plain.sharpe))


ALMOST_FLAT = from_closes(100, 100.0000001, 100.0000001)
"""The returns differ by 1e-9 only, and the double nearest to 1.000000001 is off by 1e-16."""


def almost_lost(left: float) -> tuple[Market, Floats]:
    """Long while the price falls to 1 % of itself and a fee of 1 % is due, then short."""
    return from_closes(100, 1 + 100 * left, 1, 1), np.array([1.0, -1, -1, -1])


ONE_PERCENT = CostModel(fee=0.01, spread=0, slippage=0)


def same(left: Metrics, right: Metrics) -> None:
    for field in fields(Metrics):
        np.testing.assert_array_equal(getattr(left, field.name), getattr(right, field.name))


def test_a_signal_earns_the_next_return_and_not_its_own() -> None:
    prices = from_closes(100, 110, 99, 99)
    # Long at the first close earns +10 %, short at the second one +10 %.
    result = backtest(prices, UnauditedSignals(np.array([1.0, -1.0, 0.0, 0.0])), FREE)
    assert result.metrics.total_return[0] == pytest.approx(1.1 * 1.1 - 1)
    # The same signals one bar later: nothing, then short during a bar without a move.
    late = backtest(prices, UnauditedSignals(np.array([0.0, 1.0, -1.0, 0.0])), FREE)
    assert late.metrics.total_return[0] == pytest.approx(-0.1)


def test_knowing_the_bar_that_just_ended_earns_nothing() -> None:
    prices = market(World(weather=Weather.RANDOM_WALK, bars=50_000, seed=3))
    returns = prices.bars.returns()
    own = np.concatenate([[0.0], np.sign(returns)])
    future = np.concatenate([np.sign(returns), [0.0]])
    result = backtest(prices, UnauditedSignals(np.vstack([own, future])), FREE)
    # The standard error of an annual Sharpe ratio over 198 years is 0.07.
    assert abs(result.metrics.sharpe[0]) < 0.3
    assert result.metrics.sharpe[1] > 15


def test_the_last_signal_does_not_count() -> None:
    prices = from_closes(100, 110, 120)
    metrics = [
        backtest(prices, UnauditedSignals(np.array([1.0, 1.0, last])), COSTS).metrics
        for last in (-1.0, 0.0, 1.0)
    ]
    same(metrics[0], metrics[1])
    same(metrics[0], metrics[2])


@settings(max_examples=300, deadline=None)
@given(cases(), costs, st.sampled_from([12.0, 252.0, 8766.0]))
@example((ALMOST_FLAT, np.array([1.0, 0, 0])), CostModel(fee=0.00346, spread=0, slippage=0), 252.0)
@example((ALMOST_FLAT, np.array([1.0, 0, 0])), CostModel(fee=0.01715, spread=0, slippage=0), 252.0)
@example(almost_lost(0), ONE_PERCENT, 12.0)
@example(almost_lost(9e-18), ONE_PERCENT, 12.0)
@example(almost_lost(0.9e-6), ONE_PERCENT, 12.0)
@example(almost_lost(1.1e-6), ONE_PERCENT, 12.0)
def test_agrees_with_the_plain_engine(
    case: tuple[Market, Floats], costs: CostModel, bars_per_year: float
) -> None:
    prices, signal = case
    prices = from_closes(*prices.bars.close, bars_per_year=bars_per_year)
    fast = backtest(prices, UnauditedSignals(signal), costs).metrics
    close = prices.bars.close.tolist()
    plain = plain_backtest(
        close, signal.tolist(), costs.fee, costs.spread, costs.slippage, bars_per_year
    )
    for field in fields(Metrics):
        value, expected = getattr(fast, field.name)[0], getattr(plain, field.name)
        near = 1e-9
        if field.name == "sharpe" and plain.annual_volatility > 0:
            near += sharpe_error(plain, close, bars_per_year)
        assert value == pytest.approx(expected, rel=1e-8, abs=near, nan_ok=True), field.name


@pytest.mark.parametrize("weather", list(Weather))
def test_agrees_with_the_plain_engine_in_long_markets(weather: Weather) -> None:
    prices = market(World(weather=weather, bars=1500, seed=1))
    signals = np.random.default_rng(1).uniform(-1, 1, (3, 1500))
    fast = backtest(prices, UnauditedSignals(signals), COSTS).metrics
    for v, signal in enumerate(signals):
        plain = plain_backtest(
            prices.bars.close.tolist(),
            signal.tolist(),
            COSTS.fee,
            COSTS.spread,
            COSTS.slippage,
            252.0,
        )
        for field in fields(Metrics):
            value, expected = getattr(fast, field.name)[v], getattr(plain, field.name)
            assert value == pytest.approx(expected, rel=1e-9, abs=1e-12), field.name


@settings(max_examples=150, deadline=None)
@given(cases(least=4), st.data())
def test_the_future_changes_no_past_result(
    case: tuple[Market, Floats], data: st.DataObject
) -> None:
    prices, _ = case
    n = len(prices.bars)
    known = data.draw(st.integers(3, n))
    noise = data.draw(st.lists(steps, min_size=n - known, max_size=n - known))
    close = prices.bars.close.copy()
    close[known:] = close[known - 1] * np.cumprod([1 + move for move in noise])
    other = from_closes(*close)
    rule = Momentum((1, 2))
    before = rule.signals(prices.bars, 0, 2)[:, :known]
    np.testing.assert_array_equal(rule.signals(other.bars, 0, 2)[:, :known], before)
    # What was known at the cut decides about everything up to it, the costs included.
    np.testing.assert_array_equal(
        COSTS.rates(prices.bars.close)[:known], COSTS.rates(other.bars.close)[:known]
    )
    np.testing.assert_array_equal(
        COSTS.rates(prices.bars[:known].close), COSTS.rates(prices.bars.close)[:known]
    )


@settings(max_examples=200, deadline=None)
@given(cases(), costs, costs)
def test_costs_never_increase_a_result(
    case: tuple[Market, Floats], some: CostModel, extra: CostModel
) -> None:
    prices, signal = case
    more = CostModel(
        fee=some.fee + extra.fee,
        spread=some.spread + extra.spread,
        slippage=some.slippage + extra.slippage,
    )
    free, cheap, dear = (
        backtest(prices, UnauditedSignals(signal), costs).metrics for costs in (FREE, some, more)
    )
    assert dear.log_growth[0] <= cheap.log_growth[0] + 1e-12
    assert cheap.log_growth[0] <= free.log_growth[0] + 1e-12
    assert free.costs[0] == 0


@settings(max_examples=100, deadline=None)
@given(cases(), costs)
def test_no_position_gives_no_result(case: tuple[Market, Floats], costs: CostModel) -> None:
    prices, signal = case
    metrics = backtest(prices, UnauditedSignals(np.zeros_like(signal)), costs).metrics
    for name in ("log_growth", "max_drawdown", "annual_turnover", "exposure", "costs"):
        assert getattr(metrics, name)[0] == 0, name
    assert not metrics.ruined[0]
    assert math.isnan(metrics.sharpe[0])


def test_one_and_twelve_threads_give_the_same_bits(monkeypatch: pytest.MonkeyPatch) -> None:
    prices = market(World(weather=Weather.CLUSTERS, bars=2000, seed=5))
    signals = UnauditedSignals(np.random.default_rng(5).uniform(-1, 1, (300, 2000)))
    one = backtest(prices, signals, COSTS, threads=1)
    same(one.metrics, backtest(prices, signals, COSTS, threads=12).metrics)
    # Nor does it matter how many variants are in the memory at once.
    monkeypatch.setattr("fluke.engine.run.BLOCK_BYTES", 8 * 2000 * 7)
    same(one.metrics, backtest(prices, signals, COSTS, threads=12).metrics)


def test_a_strategy_computes_with_one_thread_whatever_the_engine_uses() -> None:
    """A sum over several threads depends on their number, and a threshold makes that visible."""

    class Threshold:
        name = "threshold"
        variants = 1

        def signals(self, bars: Bars, first: int, last: int) -> Floats:
            threads.append(numba.get_num_threads())
            parts = numba.get_num_threads()
            total = sum(float(part.sum()) for part in np.array_split(values, parts))
            return np.full((last - first, len(bars)), 1.0 if total > one else -1.0)

    threads: list[int] = []
    # With some number of parts below 13 this sum rounds to another value than in one part.
    values = np.random.default_rng(0).random(1000) / 3
    one = float(values.sum())
    prices = from_closes(1, 2, 3)
    same(
        backtest(prices, Threshold(), COSTS, threads=1).metrics,
        backtest(prices, Threshold(), COSTS, threads=12).metrics,
    )
    assert threads == [1, 1]


def test_every_result_says_that_nobody_looked_for_leaks() -> None:
    prices = from_closes(1, 2, 3, 2, 3)
    assert backtest(prices, Momentum((1,)), COSTS).audit is Audit.UNCHECKED
    # A rule that reads the next close is not noticed by the engine, so it is not called checked.
    future = UnauditedSignals(np.append(np.sign(prices.bars.returns()), 0))
    assert backtest(prices, future, COSTS).audit is Audit.UNCHECKABLE
    assert "UnauditedSignals" not in fluke.engine.__all__


def test_buy_and_hold_pays_costs_once() -> None:
    prices = from_closes(100, 150, 75, 120)
    result = backtest(
        prices, UnauditedSignals(np.zeros(4)), CostModel(fee=0.01, spread=0, slippage=0)
    )
    hold = result.buy_and_hold
    assert hold.total_return[0] == pytest.approx((1.5 - 0.01) * 0.5 * 1.6 - 1)
    assert hold.max_drawdown[0] == pytest.approx(0.5)
    assert hold.costs[0] == pytest.approx(0.01)
    assert hold.exposure[0] == 1


def test_all_is_lost_only_once() -> None:
    # Short while the price triples: the loss is larger than the capital.
    prices = from_closes(100, 300, 100, 50)
    metrics = backtest(prices, UnauditedSignals(-np.ones(4)), FREE).metrics
    assert metrics.ruined[0]
    assert metrics.total_return[0] == -1
    assert metrics.max_drawdown[0] == 1
    assert metrics.exposure[0] == pytest.approx(1 / 3)


@pytest.mark.parametrize(
    ("left", "ruined"), [(0, True), (9e-18, True), (0.9e-6, True), (1.1e-6, False)]
)
def test_next_to_nothing_is_nothing(left: float, ruined: bool) -> None:
    prices, signal = almost_lost(left)
    # In exact numbers, something is left of the capital in the second case and not in the first.
    exact = F(prices.bars.close[1]) / 100 - F(ONE_PERCENT.fee)
    assert (exact > 0) == (left > 0)
    metrics = backtest(prices, UnauditedSignals(signal), ONE_PERCENT).metrics
    assert metrics.ruined[0] == ruined
    assert (metrics.log_growth[0] == -math.inf) == ruined


def test_agrees_with_fractions_on_paper() -> None:
    """Closes 100, 150, 75, 150 give the returns 1/2, -1/2 and 1."""
    prices = from_closes(100, 150, 75, 150, bars_per_year=12)
    signal = np.array([1.0, 0.5, -0.5, 0.0])
    costs = CostModel(fee=0.125, spread=0.25, slippage=0)  # A quarter of each trade.
    metrics = backtest(prices, UnauditedSignals(signal), costs).metrics
    net = [F(1, 2) - F(1, 4), -F(1, 4) - F(1, 8), -F(1, 2) - F(1, 4)]
    assert net == [F(1, 4), -F(3, 8), -F(3, 4)]
    final = (1 + net[0]) * (1 + net[1]) * (1 + net[2])
    mean = sum(net) / 3
    variance = sum((x - mean) ** 2 for x in net) / 2
    assert metrics.total_return[0] == pytest.approx(float(final - 1), rel=1e-14)
    assert metrics.annual_return[0] == pytest.approx(float(final**4 - 1), rel=1e-14)
    assert metrics.annual_volatility[0] ** 2 == pytest.approx(float(12 * variance), rel=1e-14)
    assert metrics.sharpe[0] ** 2 == pytest.approx(float(12 * mean**2 / variance), rel=1e-14)
    assert metrics.sharpe[0] < 0
    assert metrics.max_drawdown[0] == pytest.approx(float(1 - F(5, 8) * F(1, 4)), rel=1e-14)
    assert metrics.annual_turnover[0] == pytest.approx(2.5 * 4, rel=1e-14)
    assert metrics.exposure[0] == pytest.approx(2 / 3, rel=1e-14)
    assert metrics.costs[0] == pytest.approx(2.5 / 4, rel=1e-14)


def test_no_loss_is_a_plain_zero() -> None:
    drawdown = backtest(from_closes(1, 2, 3), UnauditedSignals(np.ones(3)), FREE).metrics
    assert str(drawdown.max_drawdown[0]) == "0.0"


def test_the_smallest_loss_is_a_drawdown() -> None:
    fee = CostModel(fee=1e-18, spread=0, slippage=0)
    metrics = backtest(from_closes(5, 5, 5), UnauditedSignals(np.ones(3)), fee).metrics
    assert metrics.max_drawdown[0] == pytest.approx(1e-18, rel=1e-9, abs=0)


def test_a_small_but_real_variation_has_a_sharpe_ratio() -> None:
    prices = from_closes(100, 101, 102.0100000001)
    sharpe = backtest(prices, UnauditedSignals(np.ones(3)), FREE).metrics.sharpe[0]
    moves = [F(101) / 100 - 1, F(102.0100000001) / 101 - 1]
    mean = sum(moves) / 2
    deviation = abs(moves[1] - moves[0]) / F(math.sqrt(2))
    assert sharpe == pytest.approx(float(mean / deviation) * math.sqrt(252), rel=1e-3)


@settings(max_examples=200, deadline=None)
@given(st.data(), costs, st.sampled_from([1.0, 252.0, 1e6]))
def test_the_allowed_extremes_give_numbers(
    data: st.DataObject, costs: CostModel, bars_per_year: float
) -> None:
    """At the limits of the prices nothing overflows, and a price that lives is no ruin."""
    ratio = st.sampled_from([MAX_MOVE * 0.999, 1.001 / MAX_MOVE, 1.0])
    moves = data.draw(st.lists(ratio, min_size=2, max_size=60))
    start = data.draw(st.sampled_from([MIN_PRICE * 2, 1.0, MAX_PRICE / 2]))
    close = [start]
    for move in moves:
        new = close[-1] * move
        close.append(new if MIN_PRICE <= new <= MAX_PRICE else close[-1])
    prices = from_closes(*close, bars_per_year=bars_per_year)
    signals = np.vstack([np.zeros(len(close)), np.ones(len(close))])
    result = backtest(prices, UnauditedSignals(signals), costs)
    for name in ("annual_volatility", "max_drawdown", "annual_turnover", "exposure", "costs"):
        assert np.isfinite(getattr(result.metrics, name)).all(), name
    assert result.metrics.log_growth[0] == 0
    free = backtest(prices, UnauditedSignals(signals), FREE).metrics
    assert not free.ruined[1]
    assert free.log_growth[1] == pytest.approx(math.log(close[-1] / start), abs=1e-9)
    assert np.isfinite(free.annual_log_growth).all()


def test_a_result_that_does_not_vary_has_no_sharpe_ratio() -> None:
    prices = from_closes(*(100 * 1.01**t for t in range(50)))
    assert math.isnan(backtest(prices, UnauditedSignals(np.ones(50)), FREE).metrics.sharpe[0])


@pytest.mark.parametrize("wrong", [1.01, -2.0, math.nan, math.inf])
@pytest.mark.parametrize("bar", [0, 2, 3])
def test_names_a_wrong_signal(wrong: float, bar: int) -> None:
    signals = np.zeros((3, 4))
    signals[1, bar] = wrong
    with pytest.raises(StrategyError, match=f"Variant 1 has the signal .* at bar {bar}"):
        backtest(from_closes(1, 2, 3, 4), UnauditedSignals(signals), COSTS)


@pytest.mark.parametrize(
    "signals", [np.zeros((1, 3)), np.zeros((0, 4)), np.array(["a"] * 4), np.zeros(4, dtype=complex)]
)
def test_refuses_what_is_no_table_of_signals(signals: Floats) -> None:
    with pytest.raises(StrategyError):
        backtest(from_closes(1, 2, 3, 4), UnauditedSignals(signals), COSTS)


def test_a_strategy_sees_bars_only_and_cannot_change_them() -> None:
    class Curious:
        name = "curious"
        variants = 1

        def signals(self, bars: Bars, first: int, last: int) -> Floats:
            assert type(bars) is Bars
            with pytest.raises(ValueError, match="WRITEABLE"):
                bars.close.setflags(write=True)
            return np.zeros((last - first, len(bars)))

    backtest(from_closes(1, 2, 3), Curious(), COSTS)


def test_the_engine_offers_nothing_that_takes_positions() -> None:
    assert set(fluke.engine.__all__) == {
        "CostModel",
        "Audit",
        "Metrics",
        "Results",
        "Strategy",
        "StrategyError",
        "backtest",
    }


def test_says_when_a_result_is_without_costs() -> None:
    assert FREE.is_free
    assert not CostModel(fee=0, spread=0, slippage=0.1).is_free
    with pytest.raises(ValueError, match="slippage"):
        CostModel(fee=0, spread=0)  # type: ignore[call-arg]
