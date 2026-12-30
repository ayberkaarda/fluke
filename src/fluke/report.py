"""Files that other programs read: reports of a verdict, and the forecast that the lab shows.

The shape of both has a version. The TypeScript types of the lab are made from these classes by
`studies.lab_types`, and a test fails if they are old.
"""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from fluke import provenance
from fluke.data.bars import Market
from fluke.data.checks import moment
from fluke.honesty.verdict import (
    LEVEL,
    MIN_RETURNS,
    Conclusion,
    Judgement,
    MethodName,
    NoVerdict,
    Reason,
    Verdict,
)

MAX_BYTES: Final = 1_000_000
"""A report has a few thousand."""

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

    @model_validator(mode="after")
    def _follows(self) -> Self:
        """No file can say what `judge` would not have said about the same numbers."""
        verdict = self.verdict
        if isinstance(verdict, NoVerdict):
            return self
        if verdict.costs.is_free:
            raise ValueError("There is no verdict without costs")
        if verdict.returns < MIN_RETURNS:
            raise ValueError(f"There is no verdict on less than {MIN_RETURNS} returns")
        deciding = {MethodName.REALITY_CHECK, MethodName.DEFLATED_SHARPE}
        if verdict.final_opened is not None:
            deciding.add(MethodName.NEW_DATA)
        methods = {method.name: method for method in verdict.methods}
        if len(methods) != len(verdict.methods) or methods.keys() - deciding != (
            methods.keys() & {MethodName.OVERFITTING}
        ):
            raise ValueError("The methods are not the ones of a verdict")
        if not deciding <= methods.keys():
            raise ValueError("A method that decides is missing")
        for name, method in methods.items():
            against = method.value <= LEVEL
            if (method.threshold, method.against_luck, method.decides) != (
                LEVEL,
                against,
                name in deciding,
            ):
                raise ValueError(f"What the {name} says does not follow from its value")
        speaking = [method.against_luck for method in verdict.methods]
        luck = not all(methods[name].against_luck for name in deciding)
        if luck != (verdict.conclusion is Conclusion.LUCK):
            raise ValueError("The conclusion does not follow from the methods")
        if verdict.disagreement != (any(speaking) and not all(speaking)):
            raise ValueError("The methods do not disagree as the report says")
        return self

    def write(self, path: Path) -> None:
        """Write the file. One that is there already is never replaced."""
        with path.open("x", encoding="utf-8", newline="\n") as file:
            file.write(self.model_dump_json(indent=2) + "\n")

    @classmethod
    def read(cls, path: Path) -> Self:
        """Read a file that may come from anybody."""
        with path.open("rb") as file:
            content = file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError(f"{path} is too large for a report")
        try:
            return cls.model_validate_json(content)
        except ValidationError as error:
            problem = error.errors()[0]
            place = ".".join(map(str, problem["loc"]))
            raise ValueError(
                f"{path} is no report: {place + ': ' if place else ''}{problem['msg']}"
            ) from error


def report(market: Market, verdict: Verdict, seed: int) -> Report:
    """Describe a verdict on this market, which `audit` gave with this seed."""
    bars = market.bars
    if isinstance(verdict, NoVerdict) and verdict.reason is Reason.UNCHECKABLE:
        # What follows is the message of the strategy, and that may have prices or paths in it.
        verdict = verdict.model_copy(update={"detail": verdict.detail.partition(":")[0]})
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
    commit: str
    seed: Count
