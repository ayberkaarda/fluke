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

from fluke.compiled import Floats, Ints
from fluke.data.bars import Bars, Market
from fluke.engine.costs import CostModel
from fluke.engine.run import Audit, Results, Strategy, backtest, checked_signals
from fluke.honesty.dependence import GROUPS, group_count, group_sums
from fluke.honesty.final import MIN_FINAL_RETURNS, FinalResults, check_final, open_final_period
from fluke.honesty.leakage import LeakReport, Outcome, copies, look_for_leaks
from fluke.honesty.ledger import Ledger, Measured
from fluke.honesty.overfitting import BLOCKS, MIN_VARIANTS, overfitting_probability
from fluke.honesty.reality import reality_check
from fluke.honesty.sharpe import (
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
    NOTHING_TO_JUDGE = "there is no result that could be judged"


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
        if (
            type(self.ledger) is not Ledger
            or not self.ledger.knows(results.market_key, results.trial_keys)
            or not (self.ledger.holds(results.entry) and self.ledger.holds(free.entry))
        ):
            raise RefusedError(Reason.NOT_IN_LEDGER, "the ledger of the study did not make them")
        self._can_be_judged()

    def _can_be_judged(self) -> None:
        results, free = self.results, self.free
        if results.returns is None or free.returns is None:
            raise ValueError("The results must have been made with keep_returns=True")
        if results.bars < MIN_RETURNS:
            raise RefusedError(
                Reason.TOO_SHORT, f"{results.bars} returns, and {MIN_RETURNS} are needed"
            )
        if np.isnan(sharpe_ratios(results.returns)).all():
            raise RefusedError(Reason.NOTHING_TO_JUDGE, "the returns of all variants are constant")
        if not results.metrics.costs[self.chosen] > 0:
            # Slippage follows the moves before a trade, and before the first one there are none.
            raise RefusedError(Reason.NO_COSTS, "the best variant paid nothing for its trades")
        if np.isnan(sharpe_ratios(free.returns[self.chosen : self.chosen + 1])[0]):
            raise RefusedError(
                Reason.NOTHING_TO_JUDGE,
                "without costs the returns of the best variant are constant",
            )

    @property
    def chosen(self) -> int:
        """The variant with the highest Sharpe ratio after costs."""
        assert self.results.returns is not None  # noqa: S101
        return int(np.nanargmax(sharpe_ratios(self.results.returns)))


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
    """When the study last opened a final period. None if it never did."""
    final_openings_before: int | None = None
    """How many final periods the study had opened before this one."""
    final_known: float | None = None
    """Share of the final bars that the study had used before. If there are more than a few, the
    period was not new."""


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


@dataclass(frozen=True, eq=False)
class Trials:
    """All that a study tried, as far as the tests need it."""

    sums: Floats
    """One row for each variant in the same market: its returns in groups of neighbours."""
    ratios: Floats
    """Their Sharpe ratios per bar, NaN for variants that did nothing."""
    chosen: int
    others: float = 0.0
    """How many independent trials everything else is worth: other rules, and other markets."""
    chances: int = 1
    """The number of markets, and of trials without results. Each is one more chance to be lucky."""


def _alone(returns: Floats) -> Trials:
    ratios = sharpe_ratios(returns)
    return Trials(group_sums(returns), ratios, int(np.nanargmax(ratios)))


def luck_tests(
    returns: Floats, seed: int, *, study: Trials | None = None, threads: int | None = None
) -> LuckTests:
    """Test the best variant. There is one row for each, and at least one has to vary.

    `study` has everything that was tried, these variants included. Without it they are all.
    """
    trials = _alone(returns) if study is None else study
    chosen = int(np.nanargmax(sharpe_ratios(returns)))
    best = record(returns[chosen])
    count, deviation = _worth(group_sums(returns), sharpe_ratios(returns))
    if trials.others:
        # Other rules may differ from these by their costs or their skill, which is no luck. So
        # only their number is used, and the spread is at least the one of pure luck.
        count += trials.others
        deviation = max(deviation, 1 / math.sqrt(best.bars - 1))
    luck = expected_maximum(count, deviation)
    # Copies would change the ranks without saying anything new.
    different = returns[_distinct(group_sums(returns))]
    enough = len(different) >= MIN_VARIANTS and returns.shape[1] >= 2 * BLOCKS
    varies = ~np.isnan(trials.ratios)
    place = int(np.count_nonzero(varies[: trials.chosen]))
    groups = group_count(returns[chosen])
    reality = reality_check(trials.sums[varies], place, groups, seed, threads=threads)
    return LuckTests(
        variant=chosen,
        record=best,
        effective_trials=count,
        expected_maximum=luck,
        deflated=1 - best.probability_above(luck),
        reality=min(1.0, reality * trials.chances),
        overfitting=overfitting_probability(different) if enough else None,
    )


def _worth(sums: Floats, ratios: Floats) -> tuple[float, float]:
    """How many independent trials these are worth, and how much their Sharpe ratios differ."""
    places = _distinct(sums)
    kept, their = sums[places], ratios[places]
    varies = ~np.isnan(their) & (np.ptp(kept, axis=1) > 0)
    if not varies.any():
        return float(len(places)), 0.0
    count = effective_trials(len(places), average_correlation(kept[varies]))
    return count, float(np.std(their[varies], ddof=1)) if varies.sum() > 1 else 0.0


def _distinct(sums: Floats) -> Ints:
    """The first of all variants that are the same, in the order in which they came.

    The same position in another size is the same, and so are all that never did anything.
    """
    size = np.sqrt(np.sum(sums**2, axis=1, keepdims=True))
    direction = np.divide(sums, size, out=np.zeros_like(sums), where=size > 0)
    # Copies lie next to each other in the order along any line.
    line = np.random.default_rng(0).standard_normal(GROUPS)
    order = np.argsort(np.round(direction @ line, 5), kind="stable")
    first = np.ones(len(order), dtype=np.bool_)
    for step in (1, 2, 3):
        away = np.abs(direction[order[step:]] - direction[order[:-step]])
        first[step:] &= away.max(axis=1, initial=0.0) > 1e-5
    return np.sort(order[first])


def _study(evidence: Evidence, chosen: int) -> Trials:
    """Everything that the ledger knows, seen from the chosen variant."""
    results = evidence.results
    measured = evidence.ledger.measured(results.costs.model_dump_json())
    own = measured.pop(results.market_key)
    ratios = _ratios(own, results.bars)
    shown = set(results.trial_keys)
    rest = np.array([key not in shown for key in own.keys])
    others = [_worth(other.sums, _ratios(other, 1))[0] for other in measured.values()]
    beside = _worth(own.sums[rest], ratios[rest])[0]
    missing = own.missing + sum(other.missing for other in measured.values())
    return Trials(
        sums=own.sums,
        ratios=ratios,
        chosen=own.keys.index(results.trial_keys[chosen]),
        others=beside + sum(others) + missing,
        chances=1 + len(others) + missing,
    )


def _ratios(measured: Measured, bars: int) -> Floats:
    ratios: Floats = np.divide(
        measured.sums.sum(axis=1) / bars,
        measured.deviations,
        out=np.full(len(measured.sums), np.nan),
        where=measured.deviations > 0,
    )
    return ratios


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
    chosen = evidence.chosen
    tests = luck_tests(results.returns, seed, study=_study(evidence, chosen), threads=threads)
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
    openings = evidence.ledger.openings
    if final is not None:
        belongs = (final.strategy_key, final.known_key, final.trial, final.costs)
        if belongs != (
            results.strategy_key,
            results.market_key,
            results.trial_keys[chosen],
            results.costs,
        ):
            raise ValueError("The final period belongs to another variant, market or cost model")
        if not evidence.ledger.holds(final.opening.entry):
            raise ValueError("The final period was opened in another study")
        if len(final.returns) < MIN_FINAL_RETURNS:
            raise ValueError(f"The final period needs at least {MIN_FINAL_RETURNS} returns")
        value, reached, says = final.value, None, "The variant did nothing in the final period."
        if not np.isnan(sharpe_ratios(final.returns[None, :])[0]):
            reached = _estimate(record(final.returns), year)
            says = f"In {len(final.returns)} new bars the variant reached {reached.value:.2f}."
        if final.opening.earlier:
            says += f" The study had opened a final period {final.opening.earlier} times before."
        if not final.opening.is_new:
            says += (
                f" They were not new: the study had used {final.opening.known:.0%} of them before, "
                "so they say nothing."
            )
            value = _earlier(evidence, chosen)
        methods.append(_method(MethodName.NEW_DATA, value, decides=True))
        steps.append(Step(name=StepName.NEW_DATA, before=left, after=reached, says=says))
    elif openings:
        # Whoever has looked at the final period cannot go on as if there had been none.
        value = _earlier(evidence, chosen)
        methods.append(_method(MethodName.NEW_DATA, value, decides=True))
        says = f"The study opened its final period on {openings[-1]:%Y-%m-%d}. " + (
            f"What this variant reached there still counts, with a p-value of {value:.3g}."
            if value < 1
            else "This variant has shown nothing in new bars, so it needs others."
        )
        steps.append(Step(name=StepName.NEW_DATA, before=left, after=None, says=says))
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
        final_opened=openings[-1] if openings else None,
        final_openings_before=None if final is None else final.opening.earlier,
        final_known=None if final is None else final.opening.known,
    )


def _earlier(evidence: Evidence, chosen: int) -> float:
    """The worst that this variant reached in final periods that were new, or 1 without any."""
    results = evidence.results
    outcomes = evidence.ledger.outcomes(results.market_key, results.trial_keys[chosen])
    return max((outcome.value for outcome in outcomes), default=1.0)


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
        opened = open_final_period(final, len(market.bars), new(), evidence.chosen, costs, ledger)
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
    if np.isnan(sharpe_ratios(free.returns)[chosen]):
        return ()  # It earned the same at every bar, so there is no ratio to start from.
    before = _estimate(record(free.returns[chosen]), year)
    return (Step(name=StepName.LOOK_AHEAD, before=before, after=after, says=says),)


def _check_final(market: Market, final: Market) -> None:
    known = len(market.bars)
    check_final(known, final)
    if final.bars[:known].fingerprint() != market.bars.fingerprint():
        raise ValueError("The final market must start with exactly the bars of the search")


def _method(name: MethodName, value: float, *, decides: bool) -> Method:
    return Method(
        name=name, value=value, threshold=LEVEL, against_luck=value <= LEVEL, decides=decides
    )


def _estimate(ratio: Record, bars_per_year: float, less: float = 0.0) -> Estimate:
    """Per year, after something was taken off."""
    reach = ratio.reach(INTERVAL)
    year = math.sqrt(bars_per_year)
    value = ratio.sharpe - less
    return Estimate(value=value * year, low=(value - reach) * year, high=(value + reach) * year)
