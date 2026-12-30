"""The final period: bars that are kept back until the end, and what the chosen variant does there.

A strategy never sees the whole final period. The opening is on the disk before it sees any of it,
and then it is asked at every bar anew, with the bars up to this one. See docs/methods/verdict.md.
"""

import hashlib
from dataclasses import dataclass
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import Market
from fluke.engine.costs import CostModel
from fluke.engine.run import (
    Strategy,
    StrategyError,
    blocks,
    checked_signals,
    checksums,
    net_returns,
    variants_of,
)
from fluke.honesty.identity import strategy_key
from fluke.honesty.ledger import Ledger, Opening
from fluke.honesty.sharpe import record, sharpe_ratios

MIN_FINAL_RETURNS: Final = 100
MAX_FINAL_RETURNS: Final = 20_000
"""The strategy is computed anew for each of them."""


@dataclass(frozen=True, eq=False)
class FinalResults:
    """What one variant earned in the period that was kept back until the end."""

    returns: Floats
    opening: Opening
    strategy_key: str
    known_key: str
    """Checksum of the bars before the period."""
    trial: bytes
    """Checksum of the signals in these bars."""
    variant: int
    costs: CostModel
    value: float
    """The p-value, times the number of openings so far. It is 1 if the bars were not new."""


def check_final(known: int, whole: Market) -> None:
    """Refuse a final period that is too short to say anything, or too long to compute."""
    more = len(whole.bars) - known
    if known < 2 or not MIN_FINAL_RETURNS <= more <= MAX_FINAL_RETURNS:
        raise ValueError(
            f"The final period needs {MIN_FINAL_RETURNS} to {MAX_FINAL_RETURNS:,} new bars, "
            f"and there are {more}"
        )


def open_final_period(
    market: Market, known: int, strategy: Strategy, variant: int, costs: CostModel, ledger: Ledger
) -> FinalResults:
    """Measure one variant after the first `known` bars, and note in the ledger that it was done.

    The variant was chosen without these bars, so this is no new trial. What it reached is noted
    as well, and later verdicts of the study take it into account. If the program was stopped after
    the opening, the same call finishes it under the same opening.
    """
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    check_final(known, market)
    count = variants_of(strategy)
    if not 0 <= variant < count:
        raise ValueError(f"There is no variant {variant}")
    bars = market.bars
    before = bars[:known]
    first, last = next(block for block in blocks(count, known) if variant < block[1])
    searched = checked_signals(strategy, before, first, last)[variant - first]
    if not np.array_equal(checked_signals(strategy, before, variant, variant + 1)[0], searched):
        raise StrategyError("A variant gives other signals if it is asked for alone")
    identity, trial = strategy_key(strategy), checksums(searched[None, :])[0]
    returns = bars.returns()
    parts = (identity, before.fingerprint(), trial.hex(), str(variant), costs.model_dump_json())
    opening = ledger.open_final(
        market=market.name,
        market_key=bars.fingerprint(),
        strategy=strategy.name,
        variant=variant,
        marks=bars[known - 1 :].marks(),
        plan=hashlib.sha256("\n".join(parts).encode()).hexdigest(),
    )
    # The signal of bar known - 1 is the first one that earns a final return, and the one of the
    # last bar earns nothing.
    signals = np.concatenate([searched, np.zeros(len(bars) - known)])
    for t in range(known, len(bars) - 1):
        signals[t] = checked_signals(strategy, bars[: t + 1], variant, variant + 1)[0, -1]
    net = net_returns(signals, returns, costs.rates(bars.close))[known - 1 :].copy()
    value = 1.0
    if opening.is_new:
        if not np.isnan(sharpe_ratios(net[None, :])[0]):
            # Whoever looks several times has several chances.
            value = min(1.0, (1 - record(net).probability_above(0)) * (opening.earlier + 1))
        ledger.close_final(opening, market_key=before.fingerprint(), trial=trial, value=value)
    return FinalResults(
        returns=net,
        opening=opening,
        strategy_key=identity,
        known_key=before.fingerprint(),
        trial=trial,
        variant=variant,
        costs=costs,
        value=value,
    )
