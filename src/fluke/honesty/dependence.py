"""How far returns depend on the ones before them, and tests that allow for it.

Neighbouring returns are put together in groups. Groups that are long enough are almost
independent, whatever happens inside of them. See docs/methods/statistics.md.
"""

import math
from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints

GROUPS: Final = 64
"""Groups of which the sums are kept."""
FEWEST_GROUPS: Final = 8


def edges(bars: int) -> Ints:
    """Where the groups start, and the end of the last one. Their lengths differ by 1 at most."""
    return np.arange(GROUPS + 1, dtype=np.int64) * bars // GROUPS


def group_sums(returns: Floats, groups: int = GROUPS) -> Floats:
    """The sums of neighbouring returns, one row for each row, without the use of any threads."""
    if returns.shape[1] < GROUPS:
        raise ValueError(f"At least {GROUPS} returns are needed")
    sums: Floats = np.add.reduceat(returns, edges(returns.shape[1])[:-1], axis=1)
    return joined(sums, groups)


def joined(sums: Floats, groups: int) -> Floats:
    """Fewer and longer groups. Their number has to be a part of the one there is."""
    return sums.reshape(len(sums), groups, -1).sum(axis=2)


def block_length(returns: Floats) -> float:
    """The best length of the blocks of a bootstrap with blocks of one length for these returns.

    Politis and White (2004), equation 14. The correction of 2009 does not concern this one.
    """
    bars = len(returns)
    centred = returns - returns.mean()
    transformed = np.fft.rfft(centred, 2 * bars)
    covariance = np.fft.irfft(np.abs(transformed) ** 2, 2 * bars)[:bars] / bars
    longest = math.ceil(min(3 * math.sqrt(bars), bars / 3))
    if not covariance[0] > 0:
        return 1.0
    # The last lag that matters: after it, `row` correlations in a row are close to 0.
    row = max(5, math.ceil(math.sqrt(math.log10(bars))))
    most = min(math.ceil(math.sqrt(bars)) + row, bars - row - 1)
    small = np.abs(covariance[1:] / covariance[0]) < 2 * math.sqrt(math.log10(bars) / bars)
    lag = next((m for m in range(most) if small[m : m + row].all()), most)
    window = min(2 * max(lag, 1), most)
    lags = np.arange(1, window + 1)
    weights = np.minimum(1.0, 2 * (1 - lags / window))
    parts = weights * covariance[1 : window + 1]
    spectrum = covariance[0] + 2 * parts.sum()
    slope = 2 * (lags * parts).sum()
    if not spectrum > 0:
        return float(longest)
    return float(np.clip((1.5 * slope**2 / spectrum**2 * bars) ** (1 / 3), 1.0, longest))


def group_count(returns: Floats) -> int:
    """Into how many groups these returns are cut: 64, 32, 16 or 8.

    A group is about twice as long as the best block, and at least as long as the third root of the
    number of returns.
    """
    bars = len(returns)
    length = max(2 * block_length(returns), float(np.cbrt(bars)))
    groups = GROUPS
    while groups > FEWEST_GROUPS and bars / groups < 0.875 * length:
        groups //= 2
    return groups


def student(value: float, freedom: int) -> float:
    """The distribution of Student for a whole number of degrees of freedom.

    Abramowitz and Stegun, *Handbook of Mathematical Functions*, 26.7.3 and 26.7.4.
    """
    if math.isinf(value):
        return float(value > 0)
    angle = math.atan(value / math.sqrt(freedom))
    cosine = math.cos(angle)
    odd = freedom % 2 == 1
    term = cosine if odd else 1.0
    total = 0.0 if freedom == 1 else term
    for k in range(3 if odd else 2, freedom - 1, 2):
        term *= cosine**2 * (k - 1) / k
        total += term
    inside = math.sin(angle) * total
    if odd:
        inside = 2 / math.pi * (angle + inside)
    return (1 + inside) / 2


def student_quantile(probability: float, freedom: int) -> float:
    """The inverse of `student` for probabilities above one half, by halving."""
    low, high = 0.0, 1e6
    for _ in range(100):
        middle = (low + high) / 2
        low, high = (middle, high) if student(middle, freedom) < probability else (low, middle)
    return high
