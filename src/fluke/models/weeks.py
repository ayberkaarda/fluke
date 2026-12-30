"""Everything that a page about one synthetic market of weekly bars needs, in plain numbers."""

from dataclasses import dataclass
from typing import Final, Literal

import numpy as np

from fluke.data.synthetic import World, market
from fluke.engine import CostModel
from fluke.honesty.ledger import Ledger
from fluke.models.direction import SURE, Answer, DirectionReport, Forecasts, forecast_direction
from fluke.models.features import REGIMES
from fluke.models.plan import Plan
from fluke.models.volatility import VolatilityModel, forecast_volatility

WEEKLY: Final = Plan(start=500, step=100, horizon=1, embargo=5, judged_from=700)
"""Forecasts for the next week. The first 700 weeks are for learning, 200 of them with forecasts
that only the calibration sees."""
THRESHOLDS: Final = (0.0, 0.5, 0.8, 0.9, 0.95, 0.99)

type Opinion = Literal["up", "down", "none"]


@dataclass(frozen=True)
class Week:
    """One forecast, and what happened."""

    result: float
    """The relative change of the price."""
    reach: tuple[float, ...]
    """How far the range goes to each side, for each of the levels."""
    rise: tuple[float, float]
    """The ends of the range for the chance of a rise."""
    opinion: Opinion
    regime: str
    """Calm, usual or stormy, as it looked at the time of the forecast."""


@dataclass(frozen=True)
class Kept:
    """How many weeks stayed inside a range."""

    regime: str
    """Or "all"."""
    promised: float
    kept: int
    weeks: int


@dataclass(frozen=True)
class Answered:
    """What a way to answer was worth."""

    sure: float | None
    """The threshold for an opinion, or None if there is none."""
    answered: int
    right: int


@dataclass(frozen=True)
class WeeksReport:
    """The forecasts of the boosted trees for one market."""

    seed: int
    learned: int
    """Weeks before the first one that is shown."""
    first: int
    """Number of the first shown week, counted from the first forecast, which has the number 0."""
    levels: tuple[float, ...]
    weeks: tuple[Week, ...]
    coverage: tuple[Kept, ...]
    abstention: tuple[Answered, ...]
    """One for each threshold, the lowest one first."""
    opinions: Answered
    """The ones that `weeks` has."""
    every_week: Answered
    """The model if it always has to say up or down, without calibration."""
    always_up: Answered
    trials: int


def forecast_weeks(
    world: World, costs: CostModel, ledger: Ledger, plan: Plan = WEEKLY
) -> WeeksReport:
    """Make the market and forecast it. Every threshold is a trial in the ledger."""
    if type(ledger) is not Ledger:
        raise TypeError("There are no results without a ledger")
    if plan.horizon != 1:
        raise ValueError("Range and direction are for the same week only with a horizon of 1")
    prices = market(world)
    sizes = forecast_volatility(prices, ledger, plan)
    trees = sizes.models.index(VolatilityModel.BOOSTED)
    shown = sizes.judged

    def ask(answers: tuple[Answer, ...], sure: float) -> DirectionReport:
        return forecast_direction(prices, costs, ledger, Forecasts(plan, answers, sure))

    def counted(report: DirectionReport, sure: float) -> tuple[Answered, ...]:
        came = 2 * report.rose[shown] - 1
        return tuple(
            Answered(
                sure if answer is Answer.BOOSTED_SURE else None,
                int(np.count_nonzero(said[shown])),
                int(np.count_nonzero(said[shown] == came)),
            )
            for answer, said in zip(report.answers, report.signals, strict=True)
        )

    abstention = tuple(counted(ask((Answer.BOOSTED_SURE,), sure), sure)[0] for sure in THRESHOLDS)
    report = ask((Answer.ALWAYS_UP, Answer.BOOSTED, Answer.BOOSTED_SURE), SURE)
    always_up, every_week, opinions = counted(report, SURE)
    assert report.chance is not None  # noqa: S101 - the trees were asked
    low, high = report.chance
    words: dict[int, Opinion] = {1: "up", -1: "down", 0: "none"}
    weeks = tuple(
        Week(
            result=float(sizes.moves[t]),
            reach=tuple(sizes.reach[trees, :, t].tolist()),
            rise=(float(low[t]), float(high[t])),
            opinion=words[int(report.signals[2, t])],
            regime=REGIMES[int(sizes.regimes[t])],
        )
        for t in range(shown.start, shown.stop)
    )
    held = sizes.held(sizes.reach)[trees]
    regime = sizes.regimes[shown]
    groups = [("all", np.ones(len(weeks), dtype=np.bool_))]
    groups += [(name, regime == place) for place, name in enumerate(REGIMES)]
    return WeeksReport(
        seed=world.seed,
        learned=plan.judged_from,
        first=plan.judged_from - plan.start,
        levels=sizes.levels,
        weeks=weeks,
        coverage=tuple(
            Kept(name, level, int(row[chosen].sum()), int(np.count_nonzero(chosen)))
            for name, chosen in groups
            for level, row in zip(sizes.levels, held, strict=True)
        ),
        abstention=abstention,
        opinions=opinions,
        every_week=every_week,
        always_up=always_up,
        trials=ledger.trials(),
    )
