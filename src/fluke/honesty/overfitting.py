"""How often the best variant of one half of the time falls behind in the other half.

This is the probability of backtest overfitting with combinatorially symmetric cross-validation.
See docs/methods/statistics.md.
"""

import itertools
from typing import Final

import numpy as np

from fluke.compiled import Flags, Floats, kernel, parallel_kernel, prange

BLOCKS: Final = 16
MIN_VARIANTS: Final = 10
"""With fewer variants the rank of the best one says next to nothing."""


def overfitting_probability(returns: Floats, blocks: int = BLOCKS) -> float:
    """Share of the splits in which the best variant is not above the median afterwards.

    `returns` has one row for each variant. The time is cut into equal blocks, and every choice of
    half of them is the training part once. Bars that are left over are dropped at the start.
    """
    variants, bars = returns.shape
    if blocks < 2 or blocks % 2 or bars < 2 * blocks or variants < 2:
        raise ValueError("An even number of blocks with 2 bars each and 2 variants are needed")
    length = bars // blocks
    parts = returns[:, bars - length * blocks :].reshape(variants, blocks, length)
    # One row for each block, so that the kernel walks through the variants.
    sums = np.ascontiguousarray(parts.sum(axis=2).T)
    squares = np.ascontiguousarray((parts**2).sum(axis=2).T)
    chosen = np.zeros((_choices(blocks), blocks), dtype=np.bool_)
    for row, choice in zip(chosen, itertools.combinations(range(blocks), blocks // 2), strict=True):
        row[list(choice)] = True
    ranks = _ranks(sums, squares, chosen, length * blocks // 2)
    # The logit of rank / (variants + 1) is not above 0 up to the middle.
    return float(np.mean(ranks / (variants + 1) <= 0.5))


def _choices(blocks: int) -> int:
    count = 1
    for i in range(blocks // 2):
        count = count * (blocks - i) // (i + 1)
    return count


@parallel_kernel
def _ranks(sums: Floats, squares: Floats, chosen: Flags, bars: int) -> Floats:
    """The rank in the other half of the variant that was best in the chosen half; 1 is worst."""
    variants = sums.shape[1]
    ranks = np.empty(len(chosen))
    for c in prange(len(chosen)):
        total = np.zeros((2, variants))
        square = np.zeros((2, variants))
        for s in range(chosen.shape[1]):
            side = 0 if chosen[c, s] else 1
            for v in range(variants):
                total[side, v] += sums[s, v]
                square[side, v] += squares[s, v]
        best, highest = 0, -np.inf
        for v in range(variants):
            ratio = _ratio(total[0, v], square[0, v], bars)
            if ratio > highest:
                best, highest = v, ratio
        reached = _ratio(total[1, best], square[1, best], bars)
        below, equal = 0, 0
        for v in range(variants):
            ratio = _ratio(total[1, v], square[1, v], bars)
            below += ratio < reached
            equal += ratio == reached
        # Variants with the same ratio share the mean of their ranks.
        ranks[c] = below + (equal + 1) / 2
    return ranks


@kernel
def _ratio(total: float, square: float, bars: int) -> float:
    """The Sharpe ratio, or 0 for a variant that did nothing."""
    variance = (square - total * total / bars) / (bars - 1)
    if variance <= 1e-12 * square / bars or square == 0.0:
        return 0.0
    ratio: float = total / bars / np.sqrt(variance)
    return ratio
