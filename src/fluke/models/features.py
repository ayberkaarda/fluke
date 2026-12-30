"""What the models see: numbers from closing prices up to the bar, without any unit.

Moves are divided by the usual move of the moment, so that a model that learned in calm years can
read stormy ones. No model learns before the look-ahead detector has seen the features.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

import numpy as np

from fluke.compiled import Floats, kernel
from fluke.data.bars import Bars
from fluke.honesty.leakage import LeakReport, Outcome, look_for_leaks

type Features = Callable[[Bars], Floats]
"""Gives one row for each bar and one column for each feature."""

DECAY: Final = 0.94
"""How much of the exponential average of squared returns stays from bar to bar."""
SMALLEST: Final = 1e-8
"""Added to volatilities before they are divided, for prices that stand still."""
MOVES: Final = (1, 2, 5, 10, 20, 40, 60)
WINDOWS: Final = (1, 5, 10, 22, 66)
WARM_UP: Final = 66
"""Before this bar some features are not known."""
NAMES: Final = (
    *(f"move of {n}" for n in MOVES),
    *(f"volatility of {n}" for n in WINDOWS),
    "volatility against all bars so far",
)
REGIMES: Final = ("calm", "usual", "stormy")
REGIME_BARS: Final = 500


class LeakingFeatureError(ValueError):
    """The features use bars that were not known yet, or could not be checked."""


def features(bars: Bars) -> Floats:
    """The features of each bar, NaN where there are too few bars."""
    returns = np.concatenate([[0.0], bars.returns()])
    usual = np.sqrt(average_square(bars.close)) + SMALLEST
    columns = []
    for n in MOVES:
        move = np.full(len(bars), np.nan)
        move[n:] = (bars.close[n:] / bars.close[:-n] - 1) / (usual[n:] * np.sqrt(n))
        columns.append(move)
    columns += [np.log((np.sqrt(mean_square(returns, n)) + SMALLEST) / usual) for n in WINDOWS]
    columns.append(np.log(usual / (np.sqrt(mean_square_so_far(bars.close)) + SMALLEST)))
    return np.column_stack(columns)


@kernel
def average_square(close: Floats) -> Floats:
    """Exponential average of the squared returns up to each bar. The first bar has none: 0."""
    average = np.zeros(len(close))
    for t in range(1, len(close)):
        square = (close[t] / close[t - 1] - 1) ** 2
        average[t] = square if t == 1 else DECAY * average[t - 1] + (1 - DECAY) * square
    return average


@kernel
def mean_square_so_far(close: Floats) -> Floats:
    """Mean of all squared returns up to each bar."""
    mean = np.zeros(len(close))
    for t in range(1, len(close)):
        mean[t] = mean[t - 1] + ((close[t] / close[t - 1] - 1) ** 2 - mean[t - 1]) / t
    return mean


@kernel
def mean_square(returns: Floats, window: int) -> Floats:
    """Mean of the last squared returns, NaN before there are enough. `returns[0]` is no return."""
    mean = np.full(len(returns), np.nan)
    for t in range(window, len(returns)):
        total = 0.0
        for i in range(t - window + 1, t + 1):
            total += returns[i] ** 2
        mean[t] = total / window
    return mean


@kernel
def _rank(values: Floats, window: int) -> Floats:
    """The share of the last values, this one included, that are below, equal ones as halves."""
    rank = np.zeros(len(values))
    for t in range(len(values)):
        first = max(0, t - window + 1)
        below = 0.0
        for i in range(first, t + 1):
            below += 1.0 if values[i] < values[t] else (0.5 if values[i] == values[t] else 0.0)
        rank[t] = below / (t + 1 - first)
    return rank


def regimes(bars: Bars) -> Floats:
    """0, 1 or 2 for calm, usual and stormy, as it looks at the close of each bar.

    It is the third of the last 500 bars into which the present volatility falls.
    """
    rank = _rank(average_square(bars.close), REGIME_BARS)
    return np.minimum(np.floor(rank * 3), 2.0)


@dataclass(frozen=True)
class FeatureProbe:
    """Features dressed up as signals, one variant each, so that the detector can read them."""

    make: Features
    count: int
    name: str = "features"

    @property
    def variants(self) -> int:
        """One for each feature."""
        return self.count

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """Each value pressed into the range of a signal, in its order. Unknown ones are -1."""
        values = self.make(bars)[:, first:last].T
        return np.where(np.isnan(values), -1.0, values / (1 + np.abs(values)))


def check_features(make: Features, bars: Bars, *, cuts: int = 100, seed: int = 0) -> LeakReport:
    """Send features through the look-ahead detector, and refuse them if anything is found."""
    count = make(bars).shape[1]
    report = look_for_leaks(FeatureProbe(make, count), bars, cuts=cuts, seed=seed)
    if report.outcome is not Outcome.NOTHING_FOUND:
        which = "" if report.first is None else f", feature {report.first.variant}"
        raise LeakingFeatureError(f"The detector says about the features: {report.outcome}{which}")
    return report
