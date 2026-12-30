"""Null worlds: the returns of a market in another order.

They keep the distribution of the returns, their mean included, and destroy what a rule could
have read from the past. A rule that is mostly long therefore still earns the mean return.
"""

import json

import numpy as np

from fluke.compiled import Floats, Ints
from fluke.data.bars import Bars, Market, Truth


def permuted(market: Market, seed: int) -> Market:
    """The same returns in a random order. This also destroys the clusters of volatility."""
    n = len(market.bars)
    order = _random(seed).permutation(np.arange(1, n))
    return _reordered(market, order, {"method": "permutation", "seed": seed})


def block_bootstrap(market: Market, seed: int, block: int) -> Market:
    """Blocks of returns drawn with replacement; a block that reaches the end goes on at the start.

    What happens within a block survives, clusters of volatility and short signals alike. Only
    dependence that is longer than a block is destroyed.
    """
    n = len(market.bars)
    if not 1 <= block < n:
        raise ValueError(f"A block has 1 to {n - 1} bars, not {block}")
    starts = _random(seed).integers(0, n - 1, size=-(-(n - 1) // block))
    order = (starts[:, None] + np.arange(block)).ravel()[: n - 1] % (n - 1) + 1
    return _reordered(market, order, {"method": "bootstrap", "seed": seed, "block": block})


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
        name=f"{market.name}-{settings['method']}-{settings['seed']}",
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
        truth=Truth(description=json.dumps({"from": market.name, **settings}), sharpe=0.0),
    )
