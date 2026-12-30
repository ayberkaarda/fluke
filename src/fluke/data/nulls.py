"""Null worlds: the returns of a market in another order.

What a null world shows is true on average over many of them, not in each one. A single one can
have a pattern by accident, and that is the point: it shows what accident can do. Its true answer
is therefore None and not a Sharpe ratio of 0.
"""

import json
from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints
from fluke.data.bars import Bars, Market, Truth

MIN_RETURNS: Final = 100
"""With fewer returns the last ones follow too closely from the first ones."""
MIN_BLOCKS: Final = 10


def permuted(market: Market, seed: int) -> Market:
    """The same returns in a random order, each exactly once.

    Every order is equally likely, so on average nothing in the past helps, except that a return
    that was used up cannot come again: a high return lowers the mean of the others by a share of
    1 / (number of returns - 1). Clusters of volatility are gone as well.
    """
    n = _enough(market)
    order = _random(seed).permutation(np.arange(1, n))
    return _reordered(market, order, {"method": "permutation", "seed": seed})


def block_bootstrap(market: Market, seed: int, block: int) -> Market:
    """Blocks of returns drawn with replacement; a block that reaches the end goes on at the start.

    What happens within a block survives, clusters of volatility and short signals alike. Only
    dependence across the borders of the blocks is destroyed. Some returns come several times and
    others never, so the mean and the distribution are those of the market on average only.
    """
    n = _enough(market)
    if not 1 <= block <= (n - 1) // MIN_BLOCKS:
        raise ValueError(f"A block has 1 to {(n - 1) // MIN_BLOCKS} bars here, not {block}")
    starts = _random(seed).integers(0, n - 1, size=-(-(n - 1) // block))
    order = (starts[:, None] + np.arange(block)).ravel()[: n - 1] % (n - 1) + 1
    return _reordered(market, order, {"method": "bootstrap", "seed": seed, "block": block})


def _enough(market: Market) -> int:
    n = len(market.bars)
    if n - 1 < MIN_RETURNS:
        raise ValueError(f"A null world needs at least {MIN_RETURNS} returns, not {n - 1}")
    return n


def _random(seed: int) -> np.random.Generator:
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(seed)))


def _reordered(market: Market, order: Ints, settings: dict[str, str | int]) -> Market:
    """Put bar `order[i]` at place i + 1. Every bar keeps its shape relative to the close before."""
    bars = market.bars
    before = bars.close[order - 1]
    close = bars.close[0] * np.concatenate([[1.0], np.cumprod(bars.close[order] / before)])

    def shape(values: Floats) -> Floats:
        # From the new close and not from the one before, so that rounding cannot move the close
        # out of the bar.
        scaled = values[order] / bars.close[order] * close[1:]
        return np.concatenate([values[:1], scaled])

    # Comparisons with NaN are false, so a value that the source did not give stays unknown.
    high, low, open_ = shape(bars.high), shape(bars.low), shape(bars.open)
    high = np.where(high < close, close, high)
    low = np.where(low > close, close, low)
    open_ = np.where(open_ > high, high, np.where(open_ < low, low, open_))
    return Market(
        name="-".join([market.name, *map(str, settings.values())]),
        bars=Bars(
            time=bars.time,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=bars.volume[np.concatenate([[0], order])],
        ),
        bars_per_year=market.bars_per_year,
        origin=market.origin,
        truth=Truth(description=json.dumps({"from": market.name, **settings}), sharpe=None),
    )
