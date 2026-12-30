"""Turns signals into positions and measures them.

The only way into the engine is `backtest`. It takes signals, never positions, and holds each
signal during the next bar. There is no option for anything else.
"""

from dataclasses import dataclass, fields
from typing import Final, Protocol

import numpy as np

from fluke.compiled import Flags, Floats, Ints, parallel_kernel, prange, thread_limit
from fluke.data.bars import Bars, Market
from fluke.engine.costs import CostModel

BLOCK_BYTES: Final = 64_000_000
"""Signals that are in memory at the same time."""
STEADY: Final = 1e-9
"""A result that varies less than this, relative to its mean, has no Sharpe ratio."""


class StrategyError(ValueError):
    """A strategy returned something that is not a signal."""


class Strategy(Protocol):
    """A family of rules. Each variant is one rule with its own parameters."""

    @property
    def name(self) -> str:
        """The name of the family."""

    @property
    def variants(self) -> int:
        """How many rules there are."""

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """Signals of the variants from `first` up to, but without, `last`.

        One row for each variant and one column for each bar, with values from -1 (short) to 1
        (long). The value of a bar may use this bar and earlier ones. Use 0 as long as there are
        too few bars for the rule.
        """


@dataclass(frozen=True)
class FixedSignals:
    """Signals that were computed elsewhere, one row for each variant."""

    values: Floats
    name: str = "fixed"

    @property
    def variants(self) -> int:
        """How many rows there are."""
        return int(np.atleast_2d(self.values).shape[0])

    def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
        """The rows as they were given."""
        return np.atleast_2d(self.values)[first:last]


@dataclass(frozen=True, eq=False)
class Metrics:
    """One value for each variant. Everything is after costs."""

    log_growth: Floats
    """Logarithm of the final capital divided by the first one; minus infinity if all is lost."""
    annual_return: Floats
    """The constant yearly return with the same final capital."""
    annual_volatility: Floats
    """Standard deviation of the returns per bar, times the root of the bars per year."""
    sharpe: Floats
    """Annual Sharpe ratio: mean return per bar divided by its standard deviation, times the root
    of the bars per year. NaN if the returns do not vary."""
    max_drawdown: Floats
    """The largest loss from a peak, as a fraction of the peak."""
    annual_turnover: Floats
    """Traded amount per year, as a multiple of the capital."""
    exposure: Floats
    """Mean size of the position, without its sign."""
    costs: Floats
    """Sum of all costs, each as a fraction of the capital of its time."""
    ruined: Flags
    """Whether all capital was lost. Nothing happens after that."""

    @property
    def total_return(self) -> Floats:
        """Final capital divided by the first one, minus 1."""
        return _grown(self.log_growth)


@dataclass(frozen=True, eq=False)
class Results:
    """What the variants of a strategy did in one market."""

    market: str
    strategy: str
    bars: int
    """Bars during which a position could be held: one less than the market has."""
    bars_per_year: float
    costs: CostModel
    """The costs that were charged. If `costs.is_free`, say so next to every figure."""
    metrics: Metrics
    buy_and_hold: Metrics
    """Always long, with the same costs. One value in each field."""


def backtest(
    market: Market, strategy: Strategy, costs: CostModel, *, threads: int | None = None
) -> Results:
    """Measure every variant of a strategy.

    A signal at the close of bar t earns the return from this close to the next one. The signal of
    the last bar has no next bar and does not count. A position is a constant fraction of the
    capital, and only changes of this fraction are charged. The position at the end stays open.
    """
    bars = market.bars
    returns, rates = bars.returns(), costs.rates(bars.close)
    with thread_limit(threads):
        hold = _measured(np.ones((1, len(bars))), returns, rates, market.bars_per_year)
        size = max(1, BLOCK_BYTES // (8 * len(bars)))
        parts = []
        for first in range(0, strategy.variants, size):
            last = min(first + size, strategy.variants)
            signals = _checked(strategy.signals(bars, first, last), last - first, len(bars))
            parts.append(_measured(signals, returns, rates, market.bars_per_year, first))
    if not parts:
        raise StrategyError(f"The strategy {strategy.name} has no variants")
    return Results(
        market=market.name,
        strategy=strategy.name,
        bars=len(returns),
        bars_per_year=market.bars_per_year,
        costs=costs,
        metrics=Metrics(
            **{
                field.name: np.concatenate([getattr(part, field.name) for part in parts])
                for field in fields(Metrics)
            }
        ),
        buy_and_hold=hold,
    )


def _grown(log_growth: Floats) -> Floats:
    """A relative change from its logarithm. Beyond the largest number it is infinite."""
    with np.errstate(over="ignore"):
        return np.expm1(log_growth)


def _checked(signals: Floats, variants: int, bars: int) -> Floats:
    """The signals in the form that the kernel was compiled for."""
    array = np.asarray(signals)
    if array.shape != (variants, bars):
        raise StrategyError(f"The signals have the shape {array.shape}, not {(variants, bars)}")
    if array.dtype.kind not in "biuf":
        raise StrategyError(f"The signals are of type {array.dtype} and not numbers")
    return np.require(array, np.float64, ["C", "A", "W"])


def _measured(
    signals: Floats, returns: Floats, rates: Floats, bars_per_year: float, first: int = 0
) -> Metrics:
    sums, wrong = _run(signals, returns, rates)
    if (wrong >= 0).any():
        row = int(np.argmax(wrong >= 0))
        bar = int(wrong[row])
        raise StrategyError(
            f"Variant {first + row} has the signal {signals[row, bar]} at bar {bar}. "
            "Allowed are numbers from -1 to 1"
        )
    growth, mean, squares, drawdown, turnover, exposure, costs, ruined = sums.T
    n = len(returns)
    # Of one bar alone the spread is unknown, and there is no Sharpe ratio.
    deviation = np.sqrt(squares / (n - 1)) if n > 1 else np.full(len(sums), np.nan)
    varies = deviation > STEADY * np.abs(mean)
    ratio = np.divide(mean, deviation, out=np.full(len(sums), np.nan), where=varies)
    return Metrics(
        log_growth=growth.copy(),
        annual_return=_grown(growth * bars_per_year / n),
        annual_volatility=deviation * np.sqrt(bars_per_year),
        sharpe=ratio * np.sqrt(bars_per_year),
        max_drawdown=drawdown.copy(),
        annual_turnover=turnover * bars_per_year / n,
        exposure=exposure / n,
        costs=costs.copy(),
        ruined=ruined > 0,
    )


@parallel_kernel
def _run(signals: Floats, returns: Floats, rates: Floats) -> tuple[Floats, Ints]:
    """Measure each row of signals on its own, so that threads cannot change a result.

    The second result is the first bar of each row with a wrong signal, or -1.
    """
    variants = signals.shape[0]
    sums = np.zeros((variants, 8))
    wrong = np.full(variants, -1)
    for v in prange(variants):
        growth, mean, squares = 0.0, 0.0, 0.0
        level, deepest = 1.0, 1.0  # Capital divided by its peak so far, and the lowest such value.
        turnover, exposure, costs = 0.0, 0.0, 0.0
        position = 0.0
        ruined = False
        for t in range(len(returns)):
            # The signal of bar t is held while the price goes from close t to close t + 1.
            wanted = signals[v, t]
            if not abs(wanted) <= 1.0:
                wrong[v] = t
                break
            net = 0.0
            if not ruined:
                change = abs(wanted - position)
                cost = change * rates[t]
                position = wanted
                turnover += change
                exposure += abs(position)
                costs += cost
                net = position * returns[t] - cost
                if net <= -1.0:
                    net = -1.0
                    ruined = True
                growth += np.log1p(net)
                level = min(level * (1.0 + net), 1.0)
                deepest = min(deepest, level)
            away = net - mean
            mean += away / (t + 1)
            squares += away * (net - mean)
        if wrong[v] < 0 and not abs(signals[v, len(returns)]) <= 1.0:
            wrong[v] = len(returns)
        sums[v, 0] = growth
        sums[v, 1] = mean
        sums[v, 2] = squares
        sums[v, 3] = 1.0 - deepest
        sums[v, 4] = turnover
        sums[v, 5] = exposure
        sums[v, 6] = costs
        sums[v, 7] = 1.0 if ruined else 0.0
    return sums, wrong
