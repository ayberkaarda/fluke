"""The verdict: is a result consistent with luck, or not explained by luck alone?

`judge` takes `Evidence` only, and `Evidence` cannot be made from results that nobody checked for
look-ahead, that are without costs, or whose trials are missing in the ledger. `audit` does
everything in the right order and returns either a `Judgement` or a `NoVerdict` with the reason.

The rules were fixed before the error rates were measured. See docs/methods/verdict.md.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict

from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.engine.costs import CostModel
from fluke.engine.run import (
    Audit,
    FinalResults,
    Results,
    Strategy,
    backtest,
    checked_signals,
    open_final_period,
)
from fluke.honesty.leakage import LeakReport, Outcome, copies, look_for_leaks
from fluke.honesty.ledger import Ledger
from fluke.honesty.overfitting import BLOCKS, MIN_VARIANTS, overfitting_probability
from fluke.honesty.reality import reality_check
from fluke.honesty.sharpe import (
    NORMAL,
    Record,
    average_correlation,
    effective_trials,
    expected_maximum,
    record,
    sharpe_ratios,
)

LEVEL: Final = 0.05
"""How often a verdict against luck may be wrong if there is nothing but luck."""
INTERVAL: Final = 0.90
"""Share of the cases in which the stated interval should hold the true value."""
MIN_RETURNS: Final = 500
"""The shortest series for which the error rate was measured."""
MIN_FINAL_RETURNS: Final = 100
MAX_POINT_IN_TIME: Final = 5000
"""Bars up to which a leaking strategy is computed anew at every bar."""


class Reason(StrEnum):
    """Why there is no verdict."""

    UNCHECKED = "not checked for look-ahead"
    UNCHECKABLE = "cannot be checked for look-ahead"
    LEAK = "uses bars that were not known yet"
    UNREPEATABLE = "gives other signals each time"
    NO_COSTS = "without costs"
    NOT_IN_LEDGER = "trials are missing in the ledger"
    TOO_SHORT = "too few bars"
    NOTHING_TO_JUDGE = "no variant ever had a result"


class RefusedError(ValueError):
    """There can be no verdict on these results."""

    def __init__(self, reason: Reason, detail: str) -> None:
        """Name the reason, and say in one sentence what is wrong."""
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True, eq=False)
class Evidence:
    """Results that a verdict may be based on. Making one checks everything that is needed."""

    results: Results
    """With costs, and with the returns of every bar."""
    free: Results
    """The same variants without costs, for comparison."""
    report: LeakReport
    ledger: Ledger

    def __post_init__(self) -> None:
        """Refuse whatever is not fit for a verdict."""
        results, free, report = self.results, self.free, self.report
        if results.audit is Audit.UNCHECKABLE:
            raise RefusedError(Reason.UNCHECKABLE, "the signals came without the rule behind them")
        given = (results.strategy_key, results.market_key, results.trial_keys)
        if given != (report.strategy_key, report.market_key, report.trial_keys):
            raise RefusedError(
                Reason.UNCHECKED,
                "the report on look-ahead belongs to another strategy, other settings or another "
                "market",
            )
        if report.outcome is Outcome.UNREPEATABLE:
            raise RefusedError(Reason.UNREPEATABLE, "the same bars gave different signals")
        if report.outcome is Outcome.UNCHECKABLE:
            raise RefusedError(
                Reason.UNCHECKABLE,
                f"it failed too often with fewer bars or another future: {report.problem}",
            )
        if report.outcome is not Outcome.NOTHING_FOUND:
            raise RefusedError(Reason.LEAK, "signals changed when later bars were changed")
        if results.costs.is_free:
            raise RefusedError(Reason.NO_COSTS, "every trade was free")
        if not free.costs.is_free or given != (
            free.strategy_key,
            free.market_key,
            free.trial_keys,
        ):
            raise ValueError("The results for comparison must be the same trials without costs")
        if type(self.ledger) is not Ledger or not self.ledger.knows(
            results.market_key, results.trial_keys
        ):
            raise RefusedError(Reason.NOT_IN_LEDGER, "the ledger of the study does not have them")
        if results.returns is None or free.returns is None:
            raise ValueError("The results must have been made with keep_returns=True")
        if results.bars < MIN_RETURNS:
            raise RefusedError(
                Reason.TOO_SHORT, f"{results.bars} returns, and {MIN_RETURNS} are needed"
            )
        if np.isnan(sharpe_ratios(results.returns)).all():
            raise RefusedError(Reason.NOTHING_TO_JUDGE, "the returns of all variants are constant")


class Estimate(BaseModel):
    """An annual Sharpe ratio with its uncertainty."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    value: float
    low: float
    high: float
    """The interval holds the true value in about 90 % of the cases, if nothing was selected."""


class StepName(StrEnum):
    """The corrections in the order in which they are applied. The order changes the shares."""

    LOOK_AHEAD = "look-ahead"
    COSTS = "costs"
    TRIALS = "number of trials"
    NEW_DATA = "new data"


class Step(BaseModel):
    """What one correction did to the Sharpe ratio of the chosen variant."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: StepName
    before: Estimate
    after: Estimate | None
    """None if it could not be computed. Then nothing after it can be, either."""
    says: str


class MethodName(StrEnum):
    """The methods that look at the result."""

    REALITY_CHECK = "reality check"
    DEFLATED_SHARPE = "deflated Sharpe ratio"
    OVERFITTING = "probability of overfitting"
    NEW_DATA = "new data"


class Method(BaseModel):
    """The opinion of one method."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: MethodName
    value: float
    """A p-value, or the probability of overfitting. Small values speak against luck."""
    threshold: float
    against_luck: bool
    decides: bool
    """Whether the conclusion depends on this method."""


class Conclusion(StrEnum):
    """There is nothing in between, and nothing better."""

    LUCK = "consistent with luck"
    NOT_LUCK_ALONE = "not explained by luck alone"


class Judgement(BaseModel):
    """A verdict, with everything that it rests on."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["judgement"] = "judgement"
    conclusion: Conclusion
    methods: tuple[Method, ...]
    disagreement: bool
    """Whether some methods speak against luck and others do not."""
    steps: tuple[Step, ...]
    strategy: str
    variant: int
    """The variant with the highest Sharpe ratio after costs. The verdict is about this one."""
    market: str
    returns: int
    costs: CostModel
    trials: int
    """All different variants in the ledger of the study."""
    effective_trials: float
    """How many independent trials they are worth."""
    final_opened: datetime | None = None
    final_openings_before: int | None = None
    """If this is not 0, the final period was not new any more."""


class NoVerdict(BaseModel):
    """There is no verdict, and this is why."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: Literal["no-verdict"] = "no-verdict"
    reason: Reason
    detail: str
    steps: tuple[Step, ...] = ()


type Verdict = Judgement | NoVerdict


@dataclass(frozen=True)
class LuckTests:
    """The numbers of all methods for the best of several variants."""

    variant: int
    record: Record
    effective_trials: float
    expected_maximum: float
    """The best Sharpe ratio per bar that luck alone would show."""
    deflated: float
    """1 minus the deflated Sharpe ratio, so that small values speak against luck."""
    reality: float
    overfitting: float | None
    """None with too few variants."""

    @property
    def against_luck(self) -> bool:
        """Both tests that count the trials have to say so."""
        return self.deflated <= LEVEL and self.reality <= LEVEL


def luck_tests(
    returns: Floats, seed: int, *, share: float = 1.0, threads: int | None = None
) -> LuckTests:
    """Test the best variant. There is one row for each, and at least one has to vary.

    `share` says how much of the trials of the study these are. All others count as well, but
    nothing is known about them.
    """
    if not 0 < share <= 1:
        raise ValueError("The share of the trials lies above 0 and is at most 1")
    ratios = sharpe_ratios(returns)
    varying = ~np.isnan(ratios)
    chosen = int(np.nanargmax(ratios))
    best = record(returns[chosen])
    moving = returns[varying]
    count = effective_trials(len(returns), average_correlation(moving)) / share
    deviation = float(np.std(ratios[varying], ddof=1)) if len(moving) > 1 else 0.0
    if share < 1:
        # Of the others only the number is known, so they get at least the spread of pure luck.
        deviation = max(deviation, 1 / math.sqrt(best.bars - 1))
    luck = expected_maximum(count, deviation)
    enough = len(returns) >= MIN_VARIANTS and returns.shape[1] >= 2 * BLOCKS
    return LuckTests(
        variant=chosen,
        record=best,
        effective_trials=count,
        expected_maximum=luck,
        deflated=1 - best.probability_above(luck),
        # A family with this share of all trials gets this share of the level.
        reality=min(1.0, reality_check(moving, seed, threads=threads) / share),
        overfitting=overfitting_probability(returns) if enough else None,
    )


def judge(
    evidence: Evidence,
    final: FinalResults | None = None,
    *,
    seed: int = 0,
    threads: int | None = None,
) -> Judgement:
    """Come to a verdict on the best variant."""
    results, free = evidence.results, evidence.free
    assert results.returns is not None  # noqa: S101 - Evidence has checked it
    assert free.returns is not None  # noqa: S101
    trials = evidence.ledger.trials()
    share = min(1.0, len(set(results.trial_keys)) / trials)
    tests = luck_tests(results.returns, seed, share=share, threads=threads)
    year = results.bars_per_year
    methods = [
        _method(MethodName.REALITY_CHECK, tests.reality, decides=True),
        _method(MethodName.DEFLATED_SHARPE, tests.deflated, decides=True),
    ]
    if tests.overfitting is not None:
        methods.append(_method(MethodName.OVERFITTING, tests.overfitting, decides=False))

    gross = _estimate(record(free.returns[tests.variant]), year)
    net = _estimate(tests.record, year)
    left = _estimate(tests.record, year, tests.expected_maximum)
    luck = tests.expected_maximum * math.sqrt(year)
    steps = [
        Step(
            name=StepName.LOOK_AHEAD,
            before=gross,
            after=gross,
            says="No use of later bars was found, so nothing is taken off. That is no proof.",
        ),
        Step(
            name=StepName.COSTS,
            before=gross,
            after=net,
            says=f"Fees, spread and slippage change the Sharpe ratio by "
            f"{net.value - gross.value:+.2f}.",
        ),
        Step(
            name=StepName.TRIALS,
            before=net,
            after=left,
            says=f"The best of {trials} trials, worth {tests.effective_trials:.1f} independent "
            f"ones, shows a Sharpe ratio of about {luck:.2f} by luck alone.",
        ),
    ]
    if final is not None:
        belongs = (final.strategy_key, final.known_key, final.variant, final.costs)
        if belongs != (results.strategy_key, results.market_key, tests.variant, results.costs):
            raise ValueError("The final period belongs to another variant, market or cost model")
        later = record(final.returns)
        # Whoever looks several times has several chances.
        value = min(1.0, (1 - later.probability_above(0)) * (final.opening.earlier + 1))
        methods.append(_method(MethodName.NEW_DATA, value, decides=True))
        reached = _estimate(later, year)
        says = f"In {later.bars} new bars the variant reached {reached.value:.2f}."
        if final.opening.earlier:
            says += f" They were not new: they had been opened {final.opening.earlier} times."
        steps.append(Step(name=StepName.NEW_DATA, before=left, after=reached, says=says))
    against = [method.against_luck for method in methods]
    decided = all(method.against_luck for method in methods if method.decides)
    return Judgement(
        conclusion=Conclusion.NOT_LUCK_ALONE if decided else Conclusion.LUCK,
        methods=tuple(methods),
        disagreement=any(against) and not all(against),
        steps=tuple(steps),
        strategy=results.strategy,
        variant=tests.variant,
        market=results.market,
        returns=results.bars,
        costs=results.costs,
        trials=trials,
        effective_trials=tests.effective_trials,
        final_opened=None if final is None else final.opening.opened,
        final_openings_before=None if final is None else final.opening.earlier,
    )


def audit(
    market: Market,
    strategy: Strategy,
    costs: CostModel,
    ledger: Ledger,
    *,
    final: Market | None = None,
    seed: int = 0,
    threads: int | None = None,
    fresh: Callable[[], Strategy] | None = None,
) -> Verdict:
    """Check a strategy for look-ahead, test all of its variants and judge the best one.

    `final` is the same market with later bars, which nobody has looked at. It is opened only if
    everything before allows a verdict, and the ledger notes that it was. `fresh` gives a strategy
    that has seen nothing, as for the detector.
    """
    new = fresh or copies(strategy)
    if final is not None:
        _check_final(market, final)
    if costs.is_free:
        return NoVerdict(reason=Reason.NO_COSTS, detail="every trade was free")
    report = look_for_leaks(strategy, market.bars, seed=seed, fresh=new)
    free, results = (
        backtest(market, new(), model, ledger, threads=threads, keep_returns=True)
        for model in (CostModel.none(), costs)
    )
    try:
        evidence = Evidence(results, free, report, ledger)
    except RefusedError as refused:
        steps: tuple[Step, ...] = ()
        if refused.reason is Reason.LEAK:
            steps = _without_the_future(market, strategy, results, free, ledger)
        return NoVerdict(reason=refused.reason, detail=refused.detail, steps=steps)
    opened = None
    if final is not None:
        assert results.returns is not None  # noqa: S101
        chosen = int(np.nanargmax(sharpe_ratios(results.returns)))
        known = len(market.bars)
        # One more test for look-ahead: the later bars must not change the signals before them.
        before = checked_signals(strategy, market.bars, chosen, chosen + 1)
        after = checked_signals(strategy, final.bars, chosen, chosen + 1)[:, :known]
        if np.abs(after - before).max() > 1e-9:
            return NoVerdict(
                reason=Reason.LEAK, detail="signals changed when the final bars were added"
            )
        opened = open_final_period(final, known, strategy, chosen, costs, ledger)
        if np.isnan(sharpe_ratios(opened.returns[None, :])[0]):
            return NoVerdict(
                reason=Reason.NOTHING_TO_JUDGE, detail="the variant did nothing in the new bars"
            )
    return judge(evidence, opened, seed=seed, threads=threads)


@dataclass(frozen=True)
class PointInTime:
    """One variant, computed anew at every bar with the bars up to it.

    It cannot look ahead, whatever the rule does. Where the rule fails for want of bars it gives 0.
    """

    strategy: Strategy
    variant: int
    variants: int = 1

    @property
    def name(self) -> str:
        """The name of the rule."""
        return f"{self.strategy.name}, bar by bar"

    def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
        """The last signal of each run."""
        row = np.zeros((1, len(bars)))
        for t in range(1, len(bars)):
            try:
                known = checked_signals(
                    self.strategy, bars[: t + 1], self.variant, self.variant + 1
                )
            except Exception:  # noqa: S112 - the code of the user may raise anything
                continue
            row[0, t] = known[0, -1]
        return row


def _without_the_future(
    market: Market, strategy: Strategy, results: Results, free: Results, ledger: Ledger
) -> tuple[Step, ...]:
    """Show what is left of a leaking strategy if it only gets the bars that were known."""
    assert results.returns is not None  # noqa: S101
    assert free.returns is not None  # noqa: S101
    ratios = sharpe_ratios(results.returns)
    if np.isnan(ratios).all():
        return ()
    chosen = int(np.nanargmax(ratios))
    year = market.bars_per_year
    after = None
    says = "The strategy uses later bars. What it would be worth without them was not computed."
    if len(market.bars) <= MAX_POINT_IN_TIME:
        honest = backtest(
            market, PointInTime(strategy, chosen), CostModel.none(), ledger, keep_returns=True
        )
        assert honest.returns is not None  # noqa: S101
        says = "With only the bars that were known at each moment, nothing is left to measure."
        if not np.isnan(sharpe_ratios(honest.returns)[0]):
            after = _estimate(record(honest.returns[0]), year)
            says = f"With only the bars that were known at each moment, {after.value:.2f} is left."
    before = _estimate(record(free.returns[chosen]), year)
    return (Step(name=StepName.LOOK_AHEAD, before=before, after=after, says=says),)


def _check_final(market: Market, final: Market) -> None:
    known = len(market.bars)
    if len(final.bars) - known < MIN_FINAL_RETURNS:
        raise ValueError(f"The final period needs at least {MIN_FINAL_RETURNS} new bars")
    if final.bars[:known].fingerprint() != market.bars.fingerprint():
        raise ValueError("The final market must start with exactly the bars of the search")


def _method(name: MethodName, value: float, *, decides: bool) -> Method:
    return Method(
        name=name, value=value, threshold=LEVEL, against_luck=value <= LEVEL, decides=decides
    )


def _estimate(ratio: Record, bars_per_year: float, less: float = 0.0) -> Estimate:
    """Per year, after something was taken off."""
    reach = NORMAL.inv_cdf((1 + INTERVAL) / 2) * ratio.error
    year = math.sqrt(bars_per_year)
    value = ratio.sharpe - less
    return Estimate(value=value * year, low=(value - reach) * year, high=(value + reach) * year)
