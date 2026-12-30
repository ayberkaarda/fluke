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
    return float(np.mean(_behind(sums, squares, chosen, length * blocks // 2)))


def _choices(blocks: int) -> int:
    count = 1
    for i in range(blocks // 2):
        count = count * (blocks - i) // (i + 1)
    return count


@parallel_kernel
def _behind(sums: Floats, squares: Floats, chosen: Flags, bars: int) -> Floats:
    """Whether the best variant of the chosen half is not above the median of the other half.

    If several share the first place, this is the share of them for which it holds.
    """
    variants = sums.shape[1]
    behind = np.empty(len(chosen))
    for c in prange(len(chosen)):
        total = np.zeros((2, variants))
        square = np.zeros((2, variants))
        for s in range(chosen.shape[1]):
            side = 0 if chosen[c, s] else 1
            for v in range(variants):
                total[side, v] += sums[s, v]
                square[side, v] += squares[s, v]
        inside, outside = np.empty(variants), np.empty(variants)
        for v in range(variants):
            inside[v] = _ratio(total[0, v], square[0, v], bars)
            outside[v] = _ratio(total[1, v], square[1, v], bars)
        highest = inside.max()
        first, late = 0, 0
        reached, below, equal = np.nan, 0, 0
        for v in range(variants):
            if inside[v] != highest:
                continue
            if outside[v] != reached:  # Copies have the same rank, which is counted once.
                reached = outside[v]
                below, equal = 0, 0
                for other in outside:
                    below += other < reached
                    equal += other == reached
            first += 1
            # Variants with the same ratio share the mean of their ranks. The logit of
            # rank / (variants + 1) is not above 0 up to the middle.
            late += below + (equal + 1) / 2 <= (variants + 1) / 2
        behind[c] = late / first
    return behind


@kernel
def _ratio(total: float, square: float, bars: int) -> float:
    """The Sharpe ratio, or 0 for a variant that did nothing."""
    variance = (square - total * total / bars) / (bars - 1)
    if variance <= 1e-12 * square / bars or square == 0.0:
        return 0.0
    ratio: float = total / bars / np.sqrt(variance)
    return ratio
