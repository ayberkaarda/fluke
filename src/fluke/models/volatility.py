"""Forecasts of the volatility of the next bars, and a range for the move over them.

What is forecast is the mean of the next squared returns. The square root of it is the volatility.
"""

import hashlib
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints, thread_limit
from fluke.data.bars import Bars, Market
from fluke.honesty.ledger import Ledger
from fluke.models.calibration import LEVELS, normal_reach, ranges
from fluke.models.features import (
    SMALLEST,
    WARM_UP,
    Features,
    average_square,
    check_features,
    features,
    mean_square,
    mean_square_so_far,
)
from fluke.models.features import regimes as regimes_of
from fluke.models.learners import Score, boosted, weighted_regression
from fluke.models.plan import Plan
from fluke.validate import walk_forward

LEAST: Final = 0.01
"""No forecast is below this part of the exponential average, as prices can stand still."""


class VolatilityModel(StrEnum):
    """Who makes the forecast. All but the last one are baselines."""

    ALWAYS_THE_MEAN = "always the mean"
    """The mean of all squared returns so far."""
    LAST_VALUE = "last value"
    """What the last bars were, the next ones will be."""
    AVERAGE = "exponential average"
    HAR = "adapted HAR regression"
    """A regression on the last bar, week and month. The idea is from Corsi (2009)."""
    BOOSTED = "boosted trees"


@dataclass(frozen=True, eq=False)
class VolatilityReport:
    """Forecasts of all models for one market. Bars without a forecast are NaN."""

    models: tuple[VolatilityModel, ...]
    forecasts: Floats
    """Mean of the next squared returns, one row for each model."""
    outcomes: Floats
    """What it was. NaN at the end, where it is not known yet."""
    losses: Floats
    """Logarithm of the forecast plus outcome divided by forecast, NaN before the judged bars."""
    levels: tuple[float, ...]
    moves: Floats
    """The relative change of the price over the horizon that begins at each bar."""
    reach: Floats
    """How far the calibrated range goes to each side: model, level, bar."""
    normal: Floats
    """The same without calibration, from the normal distribution."""
    regimes: Floats
    """0, 1 or 2 for calm, usual and stormy, as it looked at the time of the forecast."""
    judged: slice
    """The bars that count."""
    trees: tuple[int, ...]
    """How many trees the purged folds chose, at each time of learning."""
    trials: int
    """Different variants in the ledger."""

    def held(self, reach: Floats) -> Floats:
        """1 where the move stayed within the range, 0 where it did not, for the judged bars."""
        inside = np.abs(self.moves) <= reach
        result: Floats = inside[..., self.judged].astype(np.float64)
        return result


def forecast_volatility(
    market: Market, ledger: Ledger, plan: Plan | None = None, *, make: Features = features
) -> VolatilityReport:
    """Let all models forecast, write them into the ledger, and only then compare them.

    A forecast of volatility is no signal and has no result in money. Use a ledger of its own for
    it, or it counts as a trial without a result in every later verdict.
    """
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    plan = plan or Plan()
    bars = market.bars
    last = len(bars) - plan.horizon
    if last <= plan.judged_from:
        raise ValueError(f"The plan needs more than {plan.judged_from + plan.horizon} bars")
    check_features(make, bars, cuts=20)
    outcomes = next_squares(bars, plan.horizon)
    with thread_limit(1):
        forecasts, trees = _all(bars, outcomes, plan, make)
    ledger.record(
        market=market.name,
        market_key=bars.fingerprint(),
        strategy="volatility",
        first=0,
        costs="{}",
        bars_per_year=market.bars_per_year,
        trials=[hashlib.sha256(row.tobytes()).digest() for row in forecasts],
    )
    judged = slice(plan.judged_from, last)
    losses = np.full(forecasts.shape, np.nan)
    now = forecasts[:, judged]
    losses[:, judged] = np.log(now) + outcomes[judged] / now
    moves = np.full(len(bars), np.nan)
    moves[:last] = bars.close[plan.horizon :] / bars.close[:last] - 1
    usual = np.sqrt(forecasts * plan.horizon)
    reach = np.stack([ranges(np.abs(moves) / row, plan.horizon) * row for row in usual])
    normal = usual[:, None] * np.array([normal_reach(level) for level in LEVELS])[:, None]
    return VolatilityReport(
        models=tuple(VolatilityModel),
        forecasts=forecasts,
        outcomes=outcomes,
        losses=losses,
        levels=LEVELS,
        moves=moves,
        reach=reach,
        normal=normal,
        regimes=regimes_of(bars),
        judged=judged,
        trees=trees,
        trials=ledger.trials(),
    )


def next_squares(bars: Bars, horizon: int) -> Floats:
    """The mean of the squared returns of the next bars, NaN where they are not all known."""
    result = np.full(len(bars), np.nan)
    result[: len(bars) - horizon] = _past_squares(bars, horizon)[horizon:]
    return result


def _past_squares(bars: Bars, window: int) -> Floats:
    return mean_square(np.concatenate([[0.0], bars.returns()]), window)


def _as_used(outcomes: Floats, unit: Floats, least: Floats) -> Score:
    """The loss of the forecasts that come out in the end, and not of the multiples behind them."""

    def score(rows: Ints, said: Floats) -> float:
        forecast = np.maximum(said * unit[rows], least[rows])
        return float((np.log(forecast) + outcomes[rows] / forecast).mean())

    return score


def _all(
    bars: Bars, outcomes: Floats, plan: Plan, make: Features
) -> tuple[Floats, tuple[int, ...]]:
    average = average_square(bars.close)
    least = LEAST * average + SMALLEST**2
    past = np.column_stack([_past_squares(bars, n) for n in (1, 5, 22)])
    values = make(bars)
    # Both models learn the outcome as a multiple of the present average.
    unit = average + SMALLEST**2
    labels = np.maximum(outcomes / unit, 1e-9)
    har, trees = np.full((2, len(bars)), np.nan)
    counts = []
    for split in walk_forward(
        len(bars), start=plan.start, step=plan.step, horizon=plan.horizon, embargo=plan.embargo
    ):
        learn, now = split.train[WARM_UP:], split.test
        har[now] = weighted_regression(
            past[learn], outcomes[learn], 1 / unit[learn] ** 2, past[now]
        )
        ratio, count = boosted(
            "gamma",
            values[learn],
            labels[learn],
            values[now],
            horizon=plan.horizon,
            embargo=plan.embargo,
            score=_as_used(outcomes[learn], unit[learn], least[learn]),
        )
        trees[now] = ratio * unit[now]
        counts.append(count)
    rows = np.stack(
        [
            mean_square_so_far(bars.close),
            _past_squares(bars, plan.horizon),
            average,
            har,
            trees,
        ]
    )
    rows = np.maximum(rows, least)
    rows[:, : plan.start] = np.nan
    return rows, tuple(counts)
