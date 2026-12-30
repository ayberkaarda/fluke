"""Could the best of all variants have come out of variants that are worth nothing?

A bootstrap reality check for the largest studentised mean. All variants are resampled in the same
groups of bars, so their dependence on each other and on the bars before stays as it is. See
docs/methods/statistics.md.
"""

from typing import Final

import numpy as np

from fluke.compiled import Floats, parallel_kernel, prange, thread_limit
from fluke.honesty.dependence import joined

RESAMPLES: Final = 2000
CHUNK: Final = 16


def reality_check(
    sums: Floats,
    chosen: int,
    groups: int,
    seed: int,
    *,
    resamples: int = RESAMPLES,
    threads: int | None = None,
) -> float:
    """The p-value of the chosen variant among all of them.

    `sums` has one row for each variant with the returns of each group. Rows that do not vary are
    no rivals. More rows can only make the value larger.
    """
    if not np.isfinite(sums).all():
        raise ValueError("The returns of all variants have to be finite")
    table = joined(sums, groups)
    mean = table.mean(axis=1, keepdims=True)
    centred = table - mean
    deviation = np.sqrt(np.sum(centred**2, axis=1, keepdims=True) / (groups - 1))
    varies = deviation[:, 0] > 1e-9 * np.abs(table).max(axis=1)
    if not varies[chosen]:
        raise ValueError("The returns of the chosen variant do not vary")
    best = float(mean[chosen, 0] / deviation[chosen, 0])
    # How often each group is in each resample. The draws depend on nothing but the seed.
    random = np.random.default_rng(seed)
    draws = random.multinomial(groups, np.full(groups, 1 / groups), resamples)
    weights = np.ascontiguousarray(draws.T.astype(np.float64))
    with thread_limit(threads):
        largest = _largest(centred[varies] / deviation[varies], weights).max(axis=0)
    # The sample itself counts as one of the resamples, so the value is never 0.
    return (1 + int(np.count_nonzero(largest >= best))) / (resamples + 1)


@parallel_kernel
def _largest(table: Floats, weights: Floats) -> Floats:
    """The largest studentised mean of each resample, in every chunk of variants on its own."""
    variants, groups = table.shape
    chunks = (variants + CHUNK - 1) // CHUNK
    largest = np.full((chunks, weights.shape[1]), -np.inf)
    for c in prange(chunks):
        total, square = np.empty(weights.shape[1]), np.empty(weights.shape[1])
        for v in range(c * CHUNK, min((c + 1) * CHUNK, variants)):
            total[:] = 0.0
            square[:] = 0.0
            for g in range(groups):
                value = table[v, g]
                for r in range(len(total)):
                    part = weights[g, r] * value
                    total[r] += part
                    square[r] += part * value
            for r in range(len(total)):
                mean = total[r] / groups
                variance = (square[r] - total[r] * mean) / (groups - 1)
                # A resample of the same group again and again varies only by rounding.
                if variance > 1e-9:
                    largest[c, r] = max(largest[c, r], mean / np.sqrt(variance))
                elif mean > 1e-9:
                    largest[c, r] = np.inf
    return largest
