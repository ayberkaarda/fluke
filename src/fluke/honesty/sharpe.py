"""How certain a Sharpe ratio is, and what the best of many shows by luck.

Everything here is per bar and not per year. The formulas are explained in
docs/methods/statistics.md, with their sources.
"""

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.honesty.dependence import (
    FEWEST_GROUPS,
    GROUPS,
    group_count,
    group_sums,
    student,
    student_quantile,
)

NORMAL: Final = NormalDist()
EULER_GAMMA: Final = 0.5772156649015329
STEADY: Final = 1e-14
"""Returns that vary less than this have no Sharpe ratio, as in the engine."""


@dataclass(frozen=True)
class Record:
    """What the certainty of a Sharpe ratio depends on."""

    sharpe: float
    """Mean divided by standard deviation, per bar."""
    bars: int
    skew: float
    kurtosis: float
    """3 for a normal distribution."""
    groups: int = 0
    """Into how many groups of neighbours the returns were cut; 0 if there were too few."""
    group_error: float = 0.0
    """Standard error that allows for returns that depend on the ones before."""

    @property
    def error(self) -> float:
        """Standard error of the Sharpe ratio, if no return depends on the ones before it."""
        s = self.sharpe
        shape = 1 - self.skew * s + (self.kurtosis - 1) / 4 * s * s
        return math.sqrt(max(shape, 0.0) / (self.bars - 1))

    def probability_above(self, threshold: float) -> float:
        """The probabilistic Sharpe ratio: how sure it is that the true one is above.

        It is computed with both standard errors, and the less certain answer counts.
        """
        distance = self.sharpe - threshold
        answers = [NORMAL.cdf(distance / self.error) if self.error else float(distance > 0)]
        if self.groups:
            ratio = (
                distance / self.group_error if self.group_error else math.copysign(1e9, distance)
            )
            answers.append(student(ratio, self.groups - 1))
        return min(answers, key=lambda answer: answer if distance > 0 else -answer)

    def reach(self, share: float) -> float:
        """How far the interval that holds this share of the cases goes to each side."""
        side = (1 + share) / 2
        reaches = [NORMAL.inv_cdf(side) * self.error]
        if self.groups:
            reaches.append(student_quantile(side, self.groups - 1) * self.group_error)
        return max(reaches)


def record(returns: Floats) -> Record:
    """Describe the returns of one variant. They have to vary."""
    deviation = float(returns.std(ddof=1))
    if not deviation > STEADY:
        raise ValueError("Returns that do not vary have no Sharpe ratio")
    centred = returns - returns.mean()
    size = float(np.mean(centred**2))
    sharpe = float(returns.mean()) / deviation
    groups, group_error = 0, 0.0
    if len(returns) >= GROUPS:
        # What each return adds to the ratio, to the first order: Lo (2002), appendix A.
        scaled = centred / math.sqrt(size)
        parts = scaled - sharpe / 2 * (scaled**2 - 1)
        groups = max(FEWEST_GROUPS, min(group_count(returns), group_count(parts)))
        sums = group_sums(parts[None, :], groups)[0]
        group_error = float(sums.std(ddof=1)) * math.sqrt(groups) / len(returns)
    return Record(
        sharpe=sharpe,
        bars=len(returns),
        skew=float(np.mean(centred**3)) / size**1.5,
        kurtosis=float(np.mean(centred**4)) / size**2,
        groups=groups,
        group_error=group_error,
    )


def sharpe_ratios(returns: Floats) -> Floats:
    """One for each row, NaN for rows that do not vary."""
    mean, deviation = returns.mean(axis=1), returns.std(axis=1, ddof=1)
    ratios: Floats = np.divide(
        mean, deviation, out=np.full(len(returns), np.nan), where=deviation > STEADY
    )
    return ratios


def expected_maximum(trials: float, deviation: float) -> float:
    """The best Sharpe ratio to expect of independent trials without any skill.

    `deviation` is the standard deviation of the ratios of the trials. The formula is an
    approximation for many trials. For less than about 1.5 it would be negative, and is 0 then.
    """
    if trials <= 1:
        return 0.0
    ordinary = NORMAL.inv_cdf(1 - 1 / trials)
    extreme = NORMAL.inv_cdf(1 - 1 / (trials * math.e))
    return max(0.0, deviation * ((1 - EULER_GAMMA) * ordinary + EULER_GAMMA * extreme))


def average_correlation(returns: Floats) -> float:
    """Mean correlation of all pairs of rows. Each row has to vary."""
    count = len(returns)
    if count < 2:
        return 0.0
    centred = returns - returns.mean(axis=1, keepdims=True)
    scaled = centred / np.sqrt(np.sum(centred**2, axis=1, keepdims=True))
    # The sum over all pairs is the square of the sum, which needs no table of all pairs.
    total = float(np.sum(scaled.sum(axis=0) ** 2))
    return (total - count) / (count * (count - 1))


def effective_trials(trials: int, correlation: float) -> float:
    """How many independent trials the related ones are worth: between 1 and all of them."""
    return min(float(trials), max(1.0, correlation + (1 - correlation) * trials))
