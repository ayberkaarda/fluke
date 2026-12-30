"""Forecasts of the direction of the next bar, as signals that the engine can judge."""

from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.engine import CostModel, Results, backtest
from fluke.engine.run import checked_signals
from fluke.honesty.ledger import Ledger
from fluke.models.calibration import chance_of_a_rise
from fluke.models.features import (
    DECAY,
    WARM_UP,
    Features,
    check_features,
    features,
)
from fluke.models.learners import boosted, likelihood, logistic
from fluke.models.plan import LEAST_ROWS, Plan
from fluke.validate import walk_forward

SURE: Final = 0.9
"""The level of the range that has to lie on one side of one half. It is a chosen threshold and no
error rate: that would need outcomes that do not depend on each other."""
CUTS: Final = 20
"""Places at which the detector looks at the features before a model learns from them."""


class Answer(StrEnum):
    """Who answers, and when. The first three are baselines."""

    ALWAYS_UP = "always up"
    LAST_MOVE = "last move"
    """The next bar goes where the last one went."""
    AVERAGE_MOVE = "exponential average of moves"
    LOGISTIC = "logistic regression"
    LOGISTIC_SURE = "logistic regression with abstention"
    BOOSTED = "boosted trees"
    BOOSTED_SURE = "boosted trees with abstention"
    """An opinion only if the whole range of the chance of a rise lies on one side of one half."""


BASELINES: Final = (Answer.ALWAYS_UP, Answer.LAST_MOVE, Answer.AVERAGE_MOVE)


@dataclass(frozen=True)
class Forecasts:
    """Every way to answer is a variant: 1 for up, -1 for down, 0 for no opinion.

    The features go through the look-ahead detector before any model learns, whoever asks.

    There are no signals before the plan starts. The models learn anew on the way, always from bars
    whose next move is known, and calibrate with their own earlier forecasts.
    """

    plan: Plan = field(default_factory=Plan)
    answers: tuple[Answer, ...] = tuple(Answer)
    sure: float = SURE
    make: Features = features
    name: str = "forecasts"

    @property
    def variants(self) -> int:
        """One for each way to answer."""
        return len(self.answers)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """What each one says at each bar."""
        wanted = self.answers[first:last]
        rows = np.zeros((len(wanted), len(bars)))
        if len(bars) <= self.plan.start:
            return rows
        if set(wanted) - set(BASELINES):
            check_features(self.make, bars, cuts=CUTS)
        learned: dict[Answer, Floats] = {}
        for row, answer in zip(rows, wanted, strict=True):
            row[self.plan.start :] = self._said(answer, bars, learned)[self.plan.start :]
        return rows

    def _said(self, answer: Answer, bars: Bars, learned: dict[Answer, Floats]) -> Floats:
        returns = np.concatenate([[0.0], bars.returns()])
        if answer is Answer.ALWAYS_UP:
            return np.ones(len(bars))
        if answer is Answer.LAST_MOVE:
            return np.sign(returns)
        if answer is Answer.AVERAGE_MOVE:
            return np.sign(_average(returns))
        model = Answer.LOGISTIC if "logistic" in answer else Answer.BOOSTED
        if model not in learned:
            learned[model] = chances(bars, model, self.plan, self.make)
        if answer is model:
            return np.sign(learned[model] - 0.5)
        said: Floats = opinions(learned[model], bars, self.sure)
        return said


def _average(returns: Floats) -> Floats:
    average = np.zeros(len(returns))
    for t in range(1, len(returns)):
        average[t] = DECAY * average[t - 1] + (1 - DECAY) * returns[t]
    return average


def rises(bars: Bars) -> Floats:
    """1 if the next close is higher, 0 if it is lower, NaN if it is the same or not known."""
    move = np.append(np.sign(np.diff(bars.close)), 0.0)
    return np.where(move == 0, np.nan, (move + 1) / 2)


@lru_cache(maxsize=4)
def chances(bars: Bars, model: Answer, plan: Plan, make: Features = features) -> Floats:
    """The chance of a rise at each bar as a model says it, not calibrated yet.

    The last answers are remembered for the very same bars, which nobody can change.
    """
    rose, values = rises(bars), make(bars)
    result = np.full(len(bars), np.nan)
    walk = walk_forward(
        len(bars), start=plan.start, step=plan.step, horizon=1, embargo=plan.embargo
    )
    for split in walk:
        learn, now = split.train[WARM_UP:], split.test
        learn = learn[~np.isnan(rose[learn])]
        if len(learn) < LEAST_ROWS:
            result[now] = 0.5  # Too few moves to learn from, so there is no opinion.
            continue
        if model is Answer.LOGISTIC:
            result[now] = logistic(values[learn], rose[learn], values[now])
        else:
            result[now], _ = boosted(
                "binary",
                values[learn],
                rose[learn],
                values[now],
                horizon=1,
                embargo=plan.embargo,
                score=likelihood(rose[learn]),
            )
    result.flags.writeable = False
    return result


def opinions(chance: Floats, bars: Bars, sure: float) -> Floats:
    """1 or -1 where the whole calibrated range lies on one side of one half, else 0."""
    _, low, high = chance_of_a_rise(chance, rises(bars), sure)
    return np.where(low > 0.5, 1.0, np.where(high < 0.5, -1.0, 0.0))


@dataclass(frozen=True, eq=False)
class DirectionReport:
    """What the answers were worth in one market."""

    answers: tuple[Answer, ...]
    signals: Floats
    """1, -1 or 0 for each answer and bar."""
    rose: Floats
    """1, 0, or NaN if the price did not move."""
    chance: tuple[Floats, Floats] | None
    """The ends of the range for the chance of a rise, if the price moves, after the boosted trees.
    None if they were not asked."""
    judged: slice
    results: Results
    """The same signals in the engine, after costs. All variants are in the ledger."""

    def answered(self) -> Floats:
        """The share of all judged bars with an answer, also of those without a move."""
        return np.asarray((self.signals[:, self.judged] != 0).mean(axis=1))

    def right(self) -> Floats:
        """The share of right ones among the answers for bars that moved, NaN if there was none."""
        moved = ~np.isnan(self.rose[self.judged])
        said, rose = self.signals[:, self.judged][:, moved], self.rose[self.judged][moved]
        count = (said != 0).sum(axis=1)
        good = (said == 2 * rose - 1).sum(axis=1)
        share: Floats = np.divide(good, count, out=np.full(len(said), np.nan), where=count > 0)
        return share


def forecast_direction(
    market: Market,
    costs: CostModel,
    ledger: Ledger,
    forecasts: Forecasts | None = None,
) -> DirectionReport:
    """Send all ways to answer through the engine, and count what was right."""
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    forecasts = forecasts or Forecasts()
    bars, plan = market.bars, forecasts.plan
    if len(bars) - 1 <= plan.judged_from:
        raise ValueError(f"The plan needs more than {plan.judged_from + 1} bars")
    # The engine asks first and writes the variants down before anything is compared here.
    results = backtest(market, forecasts, costs, ledger, keep_returns=True)
    signals = checked_signals(forecasts, bars, 0, forecasts.variants)
    chance = None
    if {Answer.BOOSTED, Answer.BOOSTED_SURE} & set(forecasts.answers):
        said = chances(bars, Answer.BOOSTED, plan, forecasts.make)
        chance = chance_of_a_rise(said, rises(bars), forecasts.sure)[1:]
    return DirectionReport(
        answers=forecasts.answers,
        signals=signals,
        rose=rises(bars),
        chance=chance,
        judged=slice(plan.judged_from, len(bars) - 1),
        results=results,
    )
