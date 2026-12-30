"""Files that other programs read: reports of a verdict, and the forecast that the lab shows.

The shape of both has a version. The TypeScript types of the lab are made from these classes by
`studies.lab_types`, and a test fails if they are old.
"""

import math
import os
from collections.abc import Iterator
from datetime import datetime
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from fluke import provenance
from fluke.data.bars import Market
from fluke.data.checks import moment
from fluke.honesty.ledger import KNOWN_SHARE
from fluke.honesty.verdict import (
    LEVEL,
    MIN_RETURNS,
    Conclusion,
    Judgement,
    MethodName,
    NoVerdict,
    Reason,
    Step,
    StepName,
    Verdict,
)

MAX_BYTES: Final = 1_000_000
"""A report has a few thousand."""
MAX_TEXT: Final = 1000
ORDER: Final = [StepName.LOOK_AHEAD, StepName.COSTS, StepName.TRIALS, StepName.NEW_DATA]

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
        """No file can say what `audit` would not have said about the same numbers."""
        problem = (
            _refusal_problem(self.verdict)
            if isinstance(self.verdict, NoVerdict)
            else _judgement_problem(self.verdict, self.market)
        )
        if problem is not None:
            raise ValueError(problem)
        return self

    @classmethod
    def read(cls, path: Path) -> Self:
        """Read a file that may come from anybody. Its sentences are made anew from its numbers."""
        with path.open("rb") as file:
            content = file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise ValueError(f"{path} is too large for a report")
        try:
            found = cls.model_validate_json(content)
        except ValidationError as error:
            problem = error.errors()[0]
            place = ".".join(map(str, problem["loc"]))
            raise ValueError(
                f"{path} is no report: {place + ': ' if place else ''}{problem['msg']}"
            ) from error
        for part in (found, found.verdict):
            if missing := type(part).model_fields.keys() - part.model_fields_set:
                raise ValueError(f"{path} is no report: {', '.join(sorted(missing))} missing")
        texts = _texts(found.model_dump(mode="json"))
        if not all(text.isprintable() and len(text) <= MAX_TEXT for text in texts):
            raise ValueError(f"{path} is no report: a text in it is too long or cannot be shown")
        return found.model_copy(update={"verdict": _in_words(found.verdict)})


def _texts(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict | list):
        for part in [*value, *value.values()] if isinstance(value, dict) else value:
            yield from _texts(part)


def _refusal_problem(verdict: NoVerdict) -> str | None:
    if not verdict.steps:
        return None
    if verdict.reason is not Reason.LEAK or [step.name for step in verdict.steps] != ORDER[:1]:
        return "Only a leak has a step, and it is the one about look-ahead"
    return _estimate_problem(verdict.steps)


def _estimate_problem(steps: tuple[Step, ...]) -> str | None:
    for step in steps:
        for one in (step.before, step.after):
            if one is None:
                continue
            if not all(map(math.isfinite, (one.low, one.value, one.high))):
                return f"A Sharpe ratio of the step {step.name} is no number"
            if not one.low <= one.value <= one.high:
                return f"A Sharpe ratio of the step {step.name} is outside of its interval"
    return None


def _judgement_problem(verdict: Judgement, market: AboutMarket) -> str | None:
    """The first thing that `judge` cannot have said, or None."""
    if verdict.costs.is_free:
        return "There is no verdict without costs"
    if verdict.returns < MIN_RETURNS:
        return f"There is no verdict on less than {MIN_RETURNS} returns"
    if (verdict.market, verdict.returns) != (market.name, market.bars - 1):
        return "The verdict is about another market"
    if verdict.variant < 0 or not 0 < verdict.effective_trials <= verdict.trials * (1 + 1e-9):
        return "The numbers of variants and trials do not fit"
    return (
        _final_problem(verdict)
        or _method_problem(verdict)
        or _step_problem(verdict)
        or _estimate_problem(verdict.steps)
    )


def _final_problem(verdict: Judgement) -> str | None:
    before, known = verdict.final_openings_before, verdict.final_known
    if (before is None) != (known is None):
        return "The final period is described in part"
    if before is None or known is None:
        return None
    if verdict.final_opened is None:
        return "The final period was used and never opened"
    if before < 0 or not 0 <= known <= 1:
        return "The numbers about the final period are impossible"
    return None


def _method_problem(verdict: Judgement) -> str | None:
    deciding = {MethodName.REALITY_CHECK, MethodName.DEFLATED_SHARPE}
    if verdict.final_opened is not None:
        deciding.add(MethodName.NEW_DATA)
    methods = {method.name: method for method in verdict.methods}
    if missing := deciding - methods.keys():
        return f"What decides is missing: {', '.join(sorted(missing))}"
    if len(methods) != len(verdict.methods) or not methods.keys() <= deciding | {
        MethodName.OVERFITTING
    }:
        return "The methods are not the ones of a verdict"
    for name, method in methods.items():
        if not 0 <= method.value <= 1:  # Also for what is no number.
            return f"What the {name} found is no probability"
        if (method.threshold, method.against_luck, method.decides) != (
            LEVEL,
            method.value <= LEVEL,
            name in deciding,
        ):
            return f"What the {name} says does not follow from its value"
    against = [method.against_luck for method in verdict.methods]
    luck = not all(methods[name].against_luck for name in deciding)
    if luck != (verdict.conclusion is Conclusion.LUCK):
        return "The conclusion does not follow from the methods"
    if verdict.disagreement != (any(against) and not all(against)):
        return "The methods do not disagree as the report says"
    return None


def _step_problem(verdict: Judgement) -> str | None:
    steps = verdict.steps
    wanted = ORDER if verdict.final_opened is not None else ORDER[:3]
    if [step.name for step in steps] != wanted:
        return "The steps are not the ones of a verdict"
    if any(step.after is None for step in steps[:3]):
        return "A step has no result"
    if steps[0].before != steps[0].after:
        return "The step about look-ahead takes something off"
    if any(step.after != later.before for step, later in pairwise(steps)):
        return "A step does not begin where the one before it ends"
    luck = steps[2]
    if luck.after is not None and luck.after.value > luck.before.value:
        return "More trials make the result better"
    if verdict.final_openings_before is None and any(step.after for step in steps[3:]):
        return "There is a result in new data that were not used"
    return None


REASONS: Final = {
    Reason.UNCHECKED: "The report on look-ahead belonged to something else.",
    Reason.UNCHECKABLE: "It gave no signals, or failed too often, with fewer bars.",
    Reason.LEAK: "Signals changed when later bars were changed.",
    Reason.UNREPEATABLE: "The same bars gave different signals.",
    Reason.NO_COSTS: "Every trade was free, or the best variant paid nothing.",
    Reason.NOT_IN_LEDGER: "The ledger of the study did not make these results.",
    Reason.TOO_SHORT: f"At least {MIN_RETURNS} returns are needed.",
    Reason.NOTHING_TO_JUDGE: "The returns are constant.",
}


def _in_words(verdict: Verdict) -> Verdict:
    """The same verdict, with sentences that say nothing but what its numbers say."""
    if isinstance(verdict, NoVerdict):
        steps = tuple(
            step.model_copy(
                update={
                    "says": "The strategy uses later bars. "
                    + (
                        "What it is worth without them was not measured."
                        if step.after is None
                        else f"With only the bars known at each moment, {step.after.value:.2f} "
                        "is left."
                    )
                }
            )
            for step in verdict.steps
        )
        return verdict.model_copy(update={"detail": REASONS[verdict.reason], "steps": steps})
    changes = [
        step.after.value - step.before.value if step.after else 0.0 for step in verdict.steps
    ]
    says = [
        "No use of later bars was found, so nothing is taken off. That is no proof.",
        f"Fees, spread and slippage change the Sharpe ratio by {changes[1]:+.2f}.",
        f"The best of {verdict.trials} trials, worth {verdict.effective_trials:.1f} independent "
        f"ones, shows a Sharpe ratio of about {abs(changes[2]):.2f} by luck alone.",
    ]
    if verdict.final_opened is not None:
        says.append(_new_data_in_words(verdict))
    steps = tuple(
        step.model_copy(update={"says": text})
        for step, text in zip(verdict.steps, says, strict=True)
    )
    return verdict.model_copy(update={"steps": steps})


def _new_data_in_words(verdict: Judgement) -> str:
    value = next(one.value for one in verdict.methods if one.name is MethodName.NEW_DATA)
    if verdict.final_openings_before is None or verdict.final_known is None:
        return (
            "The final period was opened before this verdict and not again. What this variant had "
            f"shown in new bars counts, with a p-value of {value:.3g}."
        )
    after = verdict.steps[-1].after
    text = (
        "The variant did nothing in the final period."
        if after is None
        else f"In the final period the variant reached {after.value:.2f}."
    )
    if verdict.final_openings_before:
        text += f" The study had opened one {verdict.final_openings_before} times before."
    if verdict.final_known > KNOWN_SHARE:
        text += (
            f" The study had used {verdict.final_known:.0%} of these bars before, so they say "
            "nothing."
        )
    return text


class Place:
    """The file of a report, taken before the work begins and filled at its end.

    `with` takes the place, so that a run that opens the final period knows that it can keep what
    it finds. If nothing was written at the end, the place is free again.
    """

    def __init__(self, path: Path, *others: Path) -> None:
        """`others` are files that the work makes, which must not be the same one."""
        self._path = path
        self._others = others
        self._draft = path.with_name(f"{path.name}.unfinished")

    def __enter__(self) -> Self:
        """Take the place, or raise OSError or ValueError."""
        taken: list[Path] = []
        try:
            for file in (self._path, self._draft):
                file.open("x").close()
                taken.append(file)
            # Now the file is there, and the system knows each of its names.
            for other in self._others:
                if any(other.exists() and file.samefile(other) for file in taken):
                    raise ValueError(f"{self._path} is the place of the report and of {other}")
                # SQLite would take a file with such a name for its own.
                beside = os.path.normcase(other.resolve()) + "-"
                if os.path.normcase(self._path.resolve()).startswith(beside):
                    raise ValueError(f"{self._path} has a name that belongs to {other}")
        except BaseException:
            for file in taken:
                file.unlink()
            raise
        return self

    def write(self, found: Report) -> None:
        """Put the report there, all of it or nothing."""
        with self._draft.open("w", encoding="utf-8", newline="\n") as file:
            file.write(found.model_dump_json(indent=2) + "\n")
            file.flush()
            os.fsync(file.fileno())
        self._draft.replace(self._path)

    def __exit__(self, *_: object) -> None:
        """Leave nothing that is not finished."""
        if self._draft.exists():
            self._draft.unlink()
            self._path.unlink()


def _shown(text: str) -> str:
    """A name as it can be printed."""
    return "".join(c if c.isprintable() else "?" for c in text)[:MAX_TEXT]


def report(market: Market, verdict: Verdict, seed: int) -> Report:
    """Describe a verdict on this market, which `audit` gave with this seed."""
    bars = market.bars
    name = _shown(market.name)
    if isinstance(verdict, NoVerdict):
        if verdict.reason is Reason.UNCHECKABLE:
            # The message of the strategy comes last, and may have prices or paths in it.
            verdict = verdict.model_copy(update={"detail": REASONS[verdict.reason]})
    else:
        names = {"market": _shown(verdict.market), "strategy": _shown(verdict.strategy)}
        verdict = verdict.model_copy(update=names)
    return Report(
        market=AboutMarket(
            name=name,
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
