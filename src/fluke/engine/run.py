"""Turns signals into positions and measures them.

The only way into the engine is `backtest`. It takes signals, never positions, and holds each
signal during the next bar. It writes every variant to the ledger before it computes a result.
There is no option for anything else.

The shift is all that the engine guards. A strategy sees the whole series and can compute the
signal of a bar from later ones; the engine cannot notice that. Every result says so.
"""

import hashlib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, fields
from enum import StrEnum
from typing import Final, Protocol

import numba
import numpy as np

from fluke.compiled import Flags, Floats, Ints, parallel_kernel, prange, thread_limit
from fluke.data.bars import Bars, Market
from fluke.engine.costs import CostModel
from fluke.honesty.identity import strategy_key
from fluke.honesty.ledger import Entry, Ledger, Opening

BLOCK_BYTES: Final = 64_000_000
"""Signals that are in memory at the same time."""
KEPT_BYTES: Final = 2_000_000_000
"""The largest table of returns that a result keeps."""
ROUNDING: Final = 1e-14
"""Returns are exact to about 1e-16. A result that varies less than this is taken as steady, and
has no Sharpe ratio."""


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

        Numba uses one thread here, whatever the engine uses, so that the order of a sum cannot
        change a signal. Threads that a strategy starts by other means are its own business.
        """


class Audit(StrEnum):
    """What is known about looking ahead in the signals behind a result."""

    UNCHECKED = "unchecked"
    """Nobody has looked. The result may come from the future."""
    UNCHECKABLE = "uncheckable"
    """The signals came without the rule that made them, so nobody can look."""


@dataclass(frozen=True)
class UnauditedSignals:
    """Signals without a rule, one row for each variant. For tests and known answers.

    Nothing can show whether they were made with knowledge of the future. Results from them are
    marked, and are no evidence for any skill.
    """

    values: Floats
    name: str = "unaudited"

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
    annual_log_growth: Floats
    """The same for one year at the same pace."""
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

    @property
    def annual_return(self) -> Floats:
        """The constant yearly return with the same final capital."""
        return _grown(self.annual_log_growth)


@dataclass(frozen=True, eq=False)
class Results:
    """What the variants of a strategy did in one market."""

    market: str
    market_key: str
    """Checksum of the prices."""
    strategy: str
    strategy_key: str
    """Checksum of the code and the settings."""
    trial_keys: tuple[bytes, ...]
    """Checksum of the signals of each variant, as in the ledger."""
    bars: int
    """Bars during which a position could be held: one less than the market has."""
    bars_per_year: float
    audit: Audit
    """Whether the signals were checked for looking ahead. The engine itself cannot do that."""
    costs: CostModel
    """The costs that were charged. If `costs.is_free`, say so next to every figure."""
    entry: Entry
    """The last entry of these variants in the ledger."""
    trials: int
    """Different variants that the study had tested when this result was made, all markets
    together. The best of many looks good by chance alone."""
    trials_in_market: int
    """The same for this market alone."""
    metrics: Metrics
    buy_and_hold: Metrics
    """Always long, with the same costs. One value in each field. A yardstick and not a trial."""
    returns: Floats | None
    """What each variant earned in each bar after costs, one row for each, if it was asked for."""


@dataclass(frozen=True, eq=False)
class FinalResults:
    """What one variant earned in the period that was kept back until the end."""

    returns: Floats
    opening: Opening
    strategy_key: str
    known_key: str
    """Checksum of the bars before the period."""
    variant: int
    costs: CostModel


def backtest(
    market: Market,
    strategy: Strategy,
    costs: CostModel,
    ledger: Ledger,
    *,
    threads: int | None = None,
    keep_returns: bool = False,
) -> Results:
    """Write every variant of a strategy to the ledger and then measure it.

    A signal at the close of bar t earns the return from this close to the next one. The signal of
    the last bar has no next bar and does not count. A position is a constant fraction of the
    capital, and only changes of this fraction are charged. The position at the end stays open.
    `keep_returns` keeps the return of every bar, which the statistics need.
    """
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    count = variants_of(strategy)
    bars, key = market.bars, market.bars.fingerprint()
    returns, rates = bars.returns(), costs.rates(bars.close)
    if keep_returns and 8 * count * len(returns) > KEPT_BYTES:
        raise ValueError(f"The returns of so many variants need more than {KEPT_BYTES:,} bytes")
    identity = strategy_key(strategy)
    with thread_limit(threads):
        hold = _measured(np.ones((1, len(bars))), returns, rates, market.bars_per_year)[0]
        parts = []
        kept = []
        keys: list[bytes] = []
        for first, last in blocks(count, len(bars)):
            signals = checked_signals(strategy, bars, first, last)
            new = checksums(signals)
            entry = ledger.record(
                market=market.name,
                market_key=key,
                strategy=strategy.name,
                first=first,
                costs=costs.model_dump_json(),
                bars_per_year=market.bars_per_year,
                trials=new,
            )
            keys += new
            metrics, net = _measured(
                signals, returns, rates, market.bars_per_year, keep=keep_returns
            )
            parts.append(metrics)
            kept.append(net)
    trials, trials_in_market = ledger.counts(key)
    return Results(
        market=market.name,
        market_key=key,
        strategy=strategy.name,
        strategy_key=identity,
        trial_keys=tuple(keys),
        bars=len(returns),
        bars_per_year=market.bars_per_year,
        audit=(Audit.UNCHECKABLE if isinstance(strategy, UnauditedSignals) else Audit.UNCHECKED),
        costs=costs,
        entry=entry,
        trials=trials,
        trials_in_market=trials_in_market,
        metrics=Metrics(
            **{
                field.name: np.concatenate([getattr(part, field.name) for part in parts])
                for field in fields(Metrics)
            }
        ),
        buy_and_hold=hold,
        returns=np.concatenate(kept) if keep_returns else None,
    )


def open_final_period(
    market: Market, known: int, strategy: Strategy, variant: int, costs: CostModel, ledger: Ledger
) -> FinalResults:
    """Measure one variant after the first `known` bars, and note in the ledger that it was done.

    The entry is written before anything is computed. The variant was chosen without these bars, so
    this is no new trial.
    """
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    if not 2 <= known < len(market.bars) or not 0 <= variant < strategy.variants:
        raise ValueError("The final period needs bars after the known ones, and a variant")
    key = strategy_key(strategy)
    opening = ledger.open_final(
        market=market.name,
        market_key=market.bars.fingerprint(),
        strategy=strategy.name,
        variant=variant,
    )
    signals = checked_signals(strategy, market.bars, variant, variant + 1)
    rates = costs.rates(market.bars.close)
    _, net = _measured(signals, market.bars.returns(), rates, market.bars_per_year, keep=True)
    # Return i goes from close i to the next one, so this is the first that was not known.
    return FinalResults(
        returns=net[0, known - 1 :].copy(),
        opening=opening,
        strategy_key=key,
        known_key=market.bars[:known].fingerprint(),
        variant=variant,
        costs=costs,
    )


def _grown(log_growth: Floats) -> Floats:
    """A relative change from its logarithm. Beyond the largest number it is infinite."""
    with np.errstate(over="ignore"):
        return np.expm1(log_growth)


def variants_of(strategy: Strategy) -> int:
    """The number of variants, if it is one."""
    count = strategy.variants
    if isinstance(count, bool) or not isinstance(count, int | np.integer):
        raise StrategyError(f"The variants of {strategy.name} are {count!r} and not a number")
    if count < 1:
        raise StrategyError(f"The strategy {strategy.name} has no variants")
    return int(count)


def blocks(variants: int, bars: int) -> Iterator[tuple[int, int]]:
    """The variants that a strategy is asked for at once: from the first up to, without, the last.

    The detector asks in the same way, as a rule could behave differently for another number.
    """
    size = max(1, BLOCK_BYTES // (8 * bars))
    for first in range(0, variants, size):
        yield first, min(first + size, variants)


def checked_signals(strategy: Strategy, bars: Bars, first: int, last: int) -> Floats:
    """Ask a strategy for its signals, and refuse everything that is none.

    The answer is a copy. What the strategy does with its own array later changes nothing.
    """
    with thread_limit(1):
        array = np.asarray(strategy.signals(bars, first, last))
    expected = (last - first, len(bars))
    if array.shape != expected:
        raise StrategyError(f"The signals have the shape {array.shape}, not {expected}")
    if array.dtype.kind not in "biuf":
        raise StrategyError(f"The signals are of type {array.dtype} and not numbers")
    signals: Floats = np.array(array, dtype=np.float64, order="C", copy=True)
    wrong = _first_wrong(signals)
    if (wrong >= 0).any():
        row = int(np.argmax(wrong >= 0))
        bar = int(wrong[row])
        raise StrategyError(
            f"Variant {first + row} has the signal {signals[row, bar]} at bar {bar}. "
            "Allowed are numbers from -1 to 1"
        )
    return signals


@parallel_kernel
def _first_wrong(signals: Floats) -> Ints:
    """The first bar of each row with a value that is not from -1 to 1, or -1."""
    wrong = np.full(signals.shape[0], -1)
    for v in prange(signals.shape[0]):
        for t in range(signals.shape[1]):
            if not abs(signals[v, t]) <= 1.0:
                wrong[v] = t
                break
    return wrong


def checksums(signals: Floats) -> list[bytes]:
    """A checksum of each row. The last signal does not count, as it is never held."""

    def checksum(row: Floats) -> bytes:
        # Adding 0 turns -0 into 0, which is the same position.
        return hashlib.sha256((row[:-1] + 0.0).tobytes()).digest()

    with ThreadPoolExecutor(numba.get_num_threads()) as pool:
        return list(pool.map(checksum, signals))


def _measured(
    signals: Floats, returns: Floats, rates: Floats, bars_per_year: float, *, keep: bool = False
) -> tuple[Metrics, Floats]:
    net = np.zeros((len(signals), len(returns)) if keep else (0, 0))
    sums = _run(signals, returns, rates, net)
    growth, mean, squares, drawdown, turnover, exposure, costs, ruined = sums.T
    n = len(returns)
    # Of one bar alone the spread is unknown, and there is no Sharpe ratio.
    deviation = np.sqrt(squares / (n - 1)) if n > 1 else np.full(len(sums), np.nan)
    varies = deviation > ROUNDING * (1 + np.abs(mean))
    ratio = np.divide(mean, deviation, out=np.full(len(sums), np.nan), where=varies)
    metrics = Metrics(
        log_growth=growth.copy(),
        annual_log_growth=growth / n * bars_per_year,
        annual_volatility=deviation * np.sqrt(bars_per_year),
        sharpe=ratio * np.sqrt(bars_per_year),
        max_drawdown=0.0 - np.expm1(drawdown),
        annual_turnover=turnover / n * bars_per_year,
        exposure=exposure / n,
        costs=costs.copy(),
        ruined=ruined > 0,
    )
    return metrics, net


@parallel_kernel
def _run(signals: Floats, returns: Floats, rates: Floats, kept: Floats) -> Floats:
    """Measure each row of signals on its own, so that threads cannot change a result.

    The return of each bar is written into `kept`, unless it is empty.
    """
    variants = signals.shape[0]
    sums = np.zeros((variants, 8))
    for v in prange(variants):
        growth, mean, squares = 0.0, 0.0, 0.0
        # Logarithm of the capital divided by its peak so far, and the lowest such value.
        level, deepest = 0.0, 0.0
        turnover, exposure, costs = 0.0, 0.0, 0.0
        position = 0.0
        ruined = False
        for t in range(len(returns)):
            # The signal of bar t is held while the price goes from close t to close t + 1.
            wanted = signals[v, t]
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
                step = np.log1p(net)
                growth += step
                level = min(level + step, 0.0)
                deepest = min(deepest, level)
            if kept.shape[0]:
                kept[v, t] = net
            away = net - mean
            mean += away / (t + 1)
            squares += away * (net - mean)
        sums[v, 0] = growth
        sums[v, 1] = mean
        sums[v, 2] = squares
        sums[v, 3] = deepest
        sums[v, 4] = turnover
        sums[v, 5] = exposure
        sums[v, 6] = costs
        sums[v, 7] = 1.0 if ruined else 0.0
    return sums
