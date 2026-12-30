"""Files that other programs read: reports of a verdict, and the forecast that the lab shows.

The shape of both has a version. The TypeScript types of the lab are made from these classes by
`studies.lab_types`, and a test fails if they are old.
"""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fluke import provenance
from fluke.data.bars import Market
from fluke.data.checks import moment
from fluke.honesty.verdict import Judgement, NoVerdict, Verdict

type Share = Annotated[float, Field(ge=0, le=1)]
type Count = Annotated[int, Field(ge=0)]


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class AboutMarket(_Part):
    """What a report says about the prices. No price is in it, as they must not be passed on."""

    name: str
    synthetic: bool
    bars: Count
    first: datetime
    last: datetime
    bars_per_year: float


class Report(_Part):
    """A verdict with everything that is needed to repeat it."""

    version: Literal[1] = 1
    market: AboutMarket
    verdict: Annotated[Judgement | NoVerdict, Field(discriminator="kind")]
    seed: Count
    origin: provenance.Provenance


def report(market: Market, verdict: Verdict, seed: int) -> Report:
    """Describe a verdict on this market, which `audit` gave with this seed."""
    bars = market.bars
    return Report(
        market=AboutMarket(
            name=market.name,
            synthetic=market.origin.synthetic,
            bars=len(bars),
            first=moment(bars.time[0]),
            last=moment(bars.time[-1]),
            bars_per_year=market.bars_per_year,
        ),
        verdict=verdict,
        seed=seed,
        origin=provenance.collect(),
    )


class Range(_Part):
    """Where the return of a period should lie, with this probability."""

    promised: Share
    low: float
    high: float

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.low > self.high:
            raise ValueError("The low end of a range is above the high one")
        return self


class Rise(_Part):
    """The probability that the price rises, as a range."""

    low: Share
    high: Share

    @model_validator(mode="after")
    def _in_order(self) -> Self:
        if self.low > self.high:
            raise ValueError("The low end of a probability is above the high one")
        return self


class Period(_Part):
    """One forecast, and what happened."""

    result: float
    ranges: tuple[Range, ...]
    """The one that promises the most comes first."""
    rise: Rise
    opinion: Literal["up", "down", "none"]


class Coverage(_Part):
    """How often the result was inside the range."""

    regime: Literal["all", "calm", "usual", "stormy"]
    promised: Share
    kept: Count
    periods: Count

    @model_validator(mode="after")
    def _possible(self) -> Self:
        if self.kept > self.periods:
            raise ValueError("More periods were inside the range than there are")
        return self


class Answers(_Part):
    """How many periods a model gave an answer for, and how many of these were right."""

    answered: Count
    right: Count

    @model_validator(mode="after")
    def _possible(self) -> Self:
        if self.right > self.answered:
            raise ValueError("More answers were right than were given")
        return self


class Forecast(_Part):
    """The published forecast of a synthetic market."""

    version: Literal[1] = 1
    unit: Literal["day", "week", "month"]
    first: Count
    """Number of the first shown period, counted from the first forecast."""
    periods: tuple[Period, ...]
    coverage: tuple[Coverage, ...]
    abstention: tuple[Answers, ...]
    """What the direction was worth if the model answers this many times."""
    always_up: Answers
    opinions: Answers
    """All periods in which the model had an opinion, also those that are not shown."""
    learned: Count
    """Periods before the first forecast, from which the model learned."""
    commit: str
    seed: Count
