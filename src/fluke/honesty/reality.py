"""Could the best of all variants have come out of variants that are worth nothing?

A bootstrap reality check for the largest Sharpe ratio. All variants are resampled at the same
bars, so their dependence on each other stays as it is. See docs/methods/statistics.md.
"""

from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints, parallel_kernel, prange, thread_limit

RESAMPLES: Final = 2000
CHUNK: Final = 16
"""Variants that are resampled together. Their sums fit into the cache of one core."""


def reality_check(
    returns: Floats, seed: int, *, resamples: int = RESAMPLES, threads: int | None = None
) -> float:
    """The p-value of the best variant. One row for each variant, and each of them has to vary."""
    bars = returns.shape[1]
    centred = returns - returns.mean(axis=1, keepdims=True)
    deviation = returns.std(axis=1, ddof=1)
    best = float((returns.mean(axis=1) / deviation).max())
    # Scaled returns, so that one bound for rounding fits all variants.
    scaled = (centred / deviation[:, None]).T
    totals = np.vstack([np.zeros(len(returns)), np.cumsum(scaled, axis=0)])
    squares = np.vstack([np.zeros(len(returns)), np.cumsum(scaled**2, axis=0)])
    starts, ends, first = _blocks(bars, seed, resamples)
    with thread_limit(threads):
        largest = _largest(totals, squares, starts, ends, first).max(axis=0)
    # The sample itself counts as one of the resamples, so the value is never 0.
    return (1 + int(np.count_nonzero(largest >= best))) / (resamples + 1)


def block_length(bars: int) -> float:
    """Mean length of the blocks: the third root of the number of bars."""
    return max(1.0, float(np.cbrt(bars)))


def _blocks(bars: int, seed: int, resamples: int) -> tuple[Ints, Ints, Ints]:
    """Stationary bootstrap: blocks from random places with random lengths, in a circle.

    Returns the parts of the series that make up the resamples, and the first part of each.
    """
    random = np.random.default_rng(seed)
    starts: list[Ints] = []
    ends: list[Ints] = []
    first = [0]
    likely = int(2 * bars / block_length(bars)) + 20
    for _ in range(resamples):
        lengths = random.geometric(1 / block_length(bars), likely)
        while lengths.sum() < bars:
            lengths = np.append(lengths, random.geometric(1 / block_length(bars), likely))
        reach = np.cumsum(lengths)
        count = int(np.searchsorted(reach, bars)) + 1
        lengths = lengths[:count]
        lengths[-1] -= reach[count - 1] - bars
        start = random.integers(0, bars, count)
        end = start + lengths
        over = end > bars  # The end of the series is followed by its start.
        starts.append(np.concatenate([start, np.zeros(over.sum(), dtype=np.int64)]))
        ends.append(np.concatenate([np.minimum(end, bars), end[over] - bars]))
        first.append(first[-1] + len(starts[-1]))
    return np.concatenate(starts), np.concatenate(ends), np.array(first)


@parallel_kernel
def _largest(totals: Floats, squares: Floats, starts: Ints, ends: Ints, first: Ints) -> Floats:
    """The largest Sharpe ratio of each resample, in every chunk of variants on its own."""
    bars, variants = totals.shape[0] - 1, totals.shape[1]
    chunks = (variants + CHUNK - 1) // CHUNK
    largest = np.full((chunks, len(first) - 1), -np.inf)
    for c in prange(chunks):
        low, high = c * CHUNK, min((c + 1) * CHUNK, variants)
        # A copy of its own, in which the sums of one bar lie next to each other.
        some, others = totals[:, low:high].copy(), squares[:, low:high].copy()
        total, square = np.empty(high - low), np.empty(high - low)
        for r in range(len(first) - 1):
            total[:] = 0.0
            square[:] = 0.0
            for i in range(first[r], first[r + 1]):
                a, b = starts[i], ends[i]
                for v in range(high - low):
                    total[v] += some[b, v] - some[a, v]
                    square[v] += others[b, v] - others[a, v]
            for v in range(high - low):
                mean = total[v] / bars
                variance = (square[v] - total[v] * mean) / (bars - 1)
                # A resample without any trade varies only by rounding.
                if variance > 1e-9:
                    largest[c, r] = max(largest[c, r], mean / np.sqrt(variance))
                elif mean > 1e-9:
                    largest[c, r] = np.inf
    return largest
