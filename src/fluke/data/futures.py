"""The same past with another future, for the test whether a signal knows it."""

from enum import StrEnum
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import COLUMNS, MAX_PRICE, MAX_VOLUME, MIN_PRICE, Bars

JUMP: Final = 7.0
JUMPS: Final = 3


class Future(StrEnum):
    """What happens after the last known bar."""

    RISE = "rise"
    """The price and the volume become many times larger within three bars, and stay there."""
    FALL = "fall"
    """The price falls to a small part within three bars and stays there, without any volume."""
    NOISE = "noise"
    """Returns and volumes of the whole series in a random order."""


def with_future(bars: Bars, known: int, future: Future, seed: int) -> Bars:
    """Keep the first `known` bars and invent all others.

    The times stay, as a calendar is known in advance. A value that the source did not give is not
    invented either.
    """
    if not 1 <= known < len(bars):
        raise ValueError(f"Between 1 and {len(bars) - 1} bars can be known, not {known}")
    count = len(bars) - known
    random = np.random.default_rng([seed, known])
    volume = bars.volume[known:].copy()
    if future is Future.NOISE:
        growth = np.cumprod(1 + random.choice(bars.returns(), count))
        reach = 1 + np.abs(random.normal(0, 0.01, (2, count)))
        given = bars.volume[~np.isnan(bars.volume)]
        if len(given):
            volume = random.choice(given, count)
    else:
        steps = np.minimum(np.arange(1, count + 1), JUMPS)
        growth = JUMP ** (steps if future is Future.RISE else -steps)
        reach = np.ones((2, count))
        largest = np.nanmax(np.append(bars.volume, 0))
        volume = np.full(count, min(10 * largest, MAX_VOLUME) if future is Future.RISE else 0.0)
    before = bars.close[known - 1]
    close = np.clip(before * growth, 2 * MIN_PRICE, MAX_PRICE / 2)
    open_ = np.append(before, close[:-1])
    invented = {
        "open": open_,
        "high": np.minimum(np.maximum(open_, close) * reach[0], MAX_PRICE),
        "low": np.maximum(np.minimum(open_, close) / reach[1], MIN_PRICE),
        "close": close,
        "volume": volume,
    }
    return Bars(bars.time, *(_joined(getattr(bars, name), invented[name]) for name in COLUMNS))


def _joined(given: Floats, invented: Floats) -> Floats:
    known = len(given) - len(invented)
    return np.append(given[:known], np.where(np.isnan(given[known:]), np.nan, invented))
