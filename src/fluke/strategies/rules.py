"""Well-known simple rules, each as a family with one variant for each setting.

All of them see closing prices up to the bar of the signal, and give 0 while there are too few.
"""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from fluke.compiled import Floats, kernel
from fluke.data.bars import Bars

TIE: float = 1e-12
"""Two means that differ by less than this part of them are equal. Their sums are rounded."""


def _whole(name: str, values: tuple[int, ...], least: int) -> None:
    if not values or any(value < least for value in values):
        raise ValueError(f"{name} needs at least one number of bars, each at least {least}")


@dataclass(frozen=True)
class Crossings:
    """Long while the mean of the last few closes is above the mean of more of them, else short."""

    pairs: tuple[tuple[int, int], ...]
    """Bars of the short and of the long mean."""
    name: str = "crossings"

    def __post_init__(self) -> None:
        if not self.pairs or any(not 1 <= short < long for short, long in self.pairs):
            raise ValueError("Crossings need pairs of bars, the shorter mean first")

    @property
    def variants(self) -> int:
        """One for each pair."""
        return len(self.pairs)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """1 or -1, and 0 before the long mean is known."""
        rows = np.zeros((last - first, len(bars)))
        for row, (short, long) in zip(rows, self.pairs[first:last], strict=True):
            _crossing(row, bars.close, short, long)
        return rows


@kernel
def _crossing(row: Floats, close: Floats, short: int, long: int) -> None:
    quick, slow = 0.0, 0.0
    for t in range(len(close)):
        quick += close[t] - (close[t - short] if t >= short else 0.0)
        slow += close[t] - (close[t - long] if t >= long else 0.0)
        if t >= long - 1:
            row[t] = 1.0 if quick / short - slow / long > TIE * abs(slow / long) else -1.0


@dataclass(frozen=True)
class Momentum:
    """Long if the close is above the one some bars ago, short if it is below."""

    lookbacks: tuple[int, ...]
    name: str = "momentum"

    def __post_init__(self) -> None:
        _whole("Momentum", self.lookbacks, 1)

    @property
    def variants(self) -> int:
        """One for each lookback."""
        return len(self.lookbacks)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """The sign of the move."""
        rows = np.zeros((last - first, len(bars)))
        for row, back in zip(rows, self.lookbacks[first:last], strict=True):
            row[back:] = np.sign(bars.close[back:] - bars.close[:-back])
        return rows


@dataclass(frozen=True)
class BandReversal:
    """Against the move once the close leaves a band around its mean, until it is back there."""

    settings: tuple[tuple[int, float], ...]
    """Bars of the mean, and half the width of the band in standard deviations."""
    name: str = "band-reversal"

    def __post_init__(self) -> None:
        if not self.settings or any(bars < 2 or not width > 0 for bars, width in self.settings):
            raise ValueError("A band needs at least 2 bars and a width above 0")

    @property
    def variants(self) -> int:
        """One for each setting."""
        return len(self.settings)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """1 after the close fell below the band, -1 after it rose above, 0 back at the mean."""
        rows = np.zeros((last - first, len(bars)))
        for row, (window, width) in zip(rows, self.settings[first:last], strict=True):
            _reversal(row, bars.close, window, width)
        return rows


@kernel
def _reversal(row: Floats, close: Floats, window: int, width: float) -> None:
    position = 0.0
    for t in range(window - 1, len(close)):
        part = close[t - window + 1 : t + 1]
        mean = part.mean()
        reach = width * np.sqrt(((part - mean) ** 2).sum() / (window - 1))
        away = close[t] - mean
        if abs(away) <= TIE * mean:
            away = 0.0
        if away < -reach:
            position = 1.0
        elif away > reach:
            position = -1.0
        elif position * away >= 0:
            position = 0.0
        row[t] = position


@dataclass(frozen=True)
class Breakouts:
    """Long after a close above all closes of the last bars, short after one below, until then."""

    windows: tuple[int, ...]
    name: str = "breakouts"

    def __post_init__(self) -> None:
        _whole("Breakouts", self.windows, 1)

    @property
    def variants(self) -> int:
        """One for each window."""
        return len(self.windows)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """The side of the last breakout."""
        rows = np.zeros((last - first, len(bars)))
        for row, window in zip(rows, self.windows[first:last], strict=True):
            _breakout(row, bars.close, window)
        return rows


@kernel
def _breakout(row: Floats, close: Floats, window: int) -> None:
    position = 0.0
    for t in range(window, len(close)):
        before = close[t - window : t]
        if close[t] > before.max():
            position = 1.0
        elif close[t] < before.min():
            position = -1.0
        row[t] = position


@dataclass(frozen=True)
class CoinFlips:
    """Long or short by the throw of a coin. The best of many shows what luck can do."""

    variants: int
    hold: int
    """Bars until the next throw."""
    seed: int
    name: str = "coin-flips"

    def __post_init__(self) -> None:
        if self.variants < 1 or self.hold < 1 or self.seed < 0:
            raise ValueError("Coins need at least 1 variant, 1 bar and a seed from 0")

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """Each coin has its own throws, whichever others are asked for."""
        rows = np.empty((last - first, len(bars)))
        for row, coin in zip(rows, range(first, last), strict=True):
            random = np.random.default_rng([self.seed, coin])
            throws = random.random(-(-len(bars) // self.hold)) < 0.5
            hold = min(self.hold, len(bars))
            row[:] = np.repeat(np.where(throws, 1.0, -1.0), hold)[: len(bars)]
        return rows


@dataclass(frozen=True)
class SingleRule:
    """One rule, given as a function from bars to one signal for each bar."""

    rule: Callable[[Bars], Floats]
    name: str
    variants: int = 1

    def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
        """The signals of the function."""
        return np.asarray(self.rule(bars)).reshape(1, -1)
