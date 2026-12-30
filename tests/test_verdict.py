import dataclasses
from collections.abc import Callable
from pathlib import Path
from typing import get_args

import numpy as np
import pytest

from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine import CostModel, Results, StrategyError, backtest, run
from fluke.engine.run import UnauditedSignals
from fluke.honesty.final import open_final_period
from fluke.honesty.leakage import LeakReport, look_for_leaks
from fluke.honesty.ledger import Ledger
from fluke.honesty.verdict import (
    Conclusion,
    Evidence,
    Judgement,
    MethodName,
    NoVerdict,
    PointInTime,
    Reason,
    RefusedError,
    StepName,
    Verdict,
    audit,
    judge,
)
from fluke.strategies import CoinFlips, Momentum, SingleRule
from tests.leaks import LEAKING, centred_mean
from tests.worlds import COSTS, FREE

LOW = CostModel(fee=0.0002, spread=0.0002, slippage=0)


def world(sharpe: float = 0, bars: int = 1501, seed: int = 0) -> Market:
    planted = PlantedSignal(kind=SignalKind.MOMENTUM, bars=5, sharpe=sharpe) if sharpe else None
    return market(World(weather=Weather.CLUSTERS, bars=bars, seed=seed, signal=planted))


def start(whole: Market, bars: int) -> Market:
    return dataclasses.replace(whole, bars=whole.bars[:bars], truth=None)


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    return Ledger.new(tmp_path / "study.ledger")


def parts(
    prices: Market, ledger: Ledger, costs: CostModel = LOW
) -> tuple[Results, Results, LeakReport]:
    rule = Momentum((2, 5))
    results, free = (
        backtest(prices, rule, model, ledger, keep_returns=True) for model in (costs, FREE)
    )
    return results, free, look_for_leaks(rule, prices.bars, cuts=5)


def judgement(verdict: Verdict) -> Judgement:
    assert isinstance(verdict, Judgement), verdict
    return verdict


def test_luck_is_called_luck(ledger: Ledger) -> None:
    whole = world(bars=2001)
    found = judgement(audit(start(whole, 1501), CoinFlips(100, 5, 0), LOW, ledger, final=whole))
    assert found.conclusion is Conclusion.LUCK
    assert found.trials == 100
    assert found.steps[2].before.value > 0.5, "the best of a hundred coins does look good"


def test_skill_is_found_and_every_step_is_told(ledger: Ledger) -> None:
    whole = world(sharpe=4, bars=2501)
    family = Momentum(tuple(range(1, 21)))
    found = judgement(audit(start(whole, 1501), family, LOW, ledger, final=whole))
    assert found.conclusion is Conclusion.NOT_LUCK_ALONE
    assert found.variant == 4
    assert [step.name for step in found.steps] == list(StepName)
    for step in found.steps:
        for estimate in (step.before, step.after):
            assert estimate is not None
            assert estimate.low < estimate.value < estimate.high
        assert step.says
    for one, next_one in zip(found.steps, found.steps[1:], strict=False):
        assert one.after == next_one.before
    claimed, costs, trials, new = found.steps
    assert claimed.before == claimed.after
    assert costs.after is not None
    assert costs.after.value < costs.before.value
    assert trials.after is not None
    assert trials.after.value < trials.before.value
    assert new.after is not None
    assert (found.final_openings_before, found.returns) == (0, 1500)


def test_the_verdict_takes_nothing_but_evidence(ledger: Ledger) -> None:
    results, _, _ = parts(world(), ledger)
    with pytest.raises(AttributeError):
        judge(results)  # type: ignore[arg-type]
    assert set(get_args(Verdict.__value__)) == {Judgement, NoVerdict}


def test_evidence_refuses_what_nobody_checked(ledger: Ledger) -> None:
    """The report must be about this strategy, these settings and this market."""
    prices, other = world(), world(seed=1)
    results, free, report = parts(prices, ledger)
    Evidence(results, free, report, ledger)
    for wrong in (
        look_for_leaks(Momentum((2, 6)), prices.bars, cuts=5),
        look_for_leaks(Momentum((2, 5), name="other"), prices.bars, cuts=5),
        look_for_leaks(Momentum((2, 5)), other.bars, cuts=5),
        look_for_leaks(Momentum((2,)), prices.bars, cuts=5),
    ):
        with pytest.raises(RefusedError) as refused:
            Evidence(results, free, wrong, ledger)
        assert refused.value.reason is Reason.UNCHECKED


def test_evidence_refuses_the_same_signals_of_another_rule(ledger: Ledger) -> None:
    """Both rules are always long here, but one of them would look ahead before a crash."""
    prices = world()
    assert prices.bars.returns().min() > -0.08

    def always(bars: Bars) -> Floats:
        return np.ones(len(bars))

    leaking, clean = (SingleRule(rule, "long") for rule in (LEAKING["avoids crashes"](), always))
    results, free = (
        backtest(prices, leaking, costs, ledger, keep_returns=True) for costs in (LOW, FREE)
    )
    report = look_for_leaks(clean, prices.bars, cuts=5)
    assert report.trial_keys == results.trial_keys
    with pytest.raises(RefusedError) as refused:
        Evidence(results, free, report, ledger)
    assert refused.value.reason is Reason.UNCHECKED


def test_evidence_refuses_signals_without_a_rule(ledger: Ledger) -> None:
    prices = world()
    _, _, report = parts(prices, ledger)
    signals = UnauditedSignals(Momentum((2, 5)).signals(prices.bars, 0, 2))
    results, free = (
        backtest(prices, signals, costs, ledger, keep_returns=True) for costs in (LOW, FREE)
    )
    with pytest.raises(RefusedError) as refused:
        Evidence(results, free, report, ledger)
    assert refused.value.reason is Reason.UNCHECKABLE


def test_too_few_comparisons_are_no_leak_and_no_verdict(ledger: Ledger) -> None:
    def needs_everything(bars: Bars) -> Floats:
        result: Floats = np.sign(bars.close - bars.open) + 0 * bars.close[1500]
        return result

    found = audit(world(), SingleRule(needs_everything, "x"), LOW, ledger)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.UNCHECKABLE


def test_a_memory_of_the_module_does_not_hide_a_leak(ledger: Ledger) -> None:
    memory: list[Floats] = []

    def filled_once(bars: Bars) -> Floats:
        if not memory:
            memory.append(np.tanh(bars.close - bars.close.mean()))
        return np.resize(memory[0], len(bars))

    def fresh() -> SingleRule:
        memory.clear()
        return SingleRule(filled_once, "x")

    found = audit(world(), fresh(), LOW, ledger, fresh=fresh)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.LEAK


def test_evidence_refuses_free_trades_and_unknown_trials(ledger: Ledger, tmp_path: Path) -> None:
    prices = world()
    results, free, report = parts(prices, ledger)
    with pytest.raises(RefusedError) as refused:
        Evidence(free, free, report, ledger)
    assert refused.value.reason is Reason.NO_COSTS
    with pytest.raises(RefusedError) as refused:
        Evidence(results, free, report, Ledger.new(tmp_path / "another.ledger"))
    assert refused.value.reason is Reason.NOT_IN_LEDGER
    with pytest.raises(ValueError, match="for comparison"):
        Evidence(results, results, report, ledger)
    with pytest.raises(ValueError, match="keep_returns"):
        Evidence(dataclasses.replace(results, returns=None), free, report, ledger)


def test_no_verdict_names_its_reason(ledger: Ledger) -> None:
    random = np.random.default_rng(0)
    cases = (
        (SingleRule(centred_mean, "x"), LOW, 1501, Reason.LEAK),
        (Momentum((2,)), FREE, 1501, Reason.NO_COSTS),
        (Momentum((2,)), LOW, 500, Reason.TOO_SHORT),
        (SingleRule(lambda b: np.zeros(len(b)), "x"), LOW, 1501, Reason.NOTHING_TO_JUDGE),
        (SingleRule(lambda b: random.random(len(b)), "x"), LOW, 1501, Reason.UNCHECKED),
    )
    for strategy, costs, bars, reason in cases:
        found = audit(world(bars=bars), strategy, costs, ledger)
        assert isinstance(found, NoVerdict)
        # Random signals are not even the same ones that the detector saw.
        assert found.reason is reason, found


def test_a_leak_shows_what_is_left_without_the_future(ledger: Ledger) -> None:
    found = audit(world(), SingleRule(centred_mean, "x"), LOW, ledger)
    assert isinstance(found, NoVerdict)
    (step,) = found.steps
    assert step.name is StepName.LOOK_AHEAD
    assert step.before.value > 3
    assert step.after is not None
    assert step.after.value < 1.5


def test_a_leak_that_earns_the_same_at_every_bar_is_still_the_reason(ledger: Ledger) -> None:
    """Without costs such a result has no Sharpe ratio, so there is no step to show."""

    def next_move(bars: Bars) -> Floats:
        close = bars.close
        return np.append(np.sign(np.diff(close)), 0.0)

    prices = world(bars=600)
    moves = np.where(np.arange(599) % 2, 1.01, 0.99)
    close = 100 * np.cumprod(np.append(1.0, moves))
    bars = dataclasses.replace(prices.bars, open=close, high=close, low=close, close=close)
    found = audit(dataclasses.replace(prices, bars=bars), SingleRule(next_move, "x"), LOW, ledger)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.LEAK
    assert found.steps == ()


def test_point_in_time_changes_nothing_for_an_honest_rule() -> None:
    prices = world(bars=300)
    rule = Momentum((3, 7))
    np.testing.assert_array_equal(
        PointInTime(rule, 1).signals(prices.bars, 0, 1), rule.signals(prices.bars, 1, 2)
    )


def values(found: Judgement) -> dict[MethodName, float]:
    return {method.name: method.value for method in found.methods}


def test_trials_that_are_not_shown_count_as_well(ledger: Ledger) -> None:
    """Whoever hands in only the best one of many does not get around the number of trials."""
    prices = world(sharpe=2, bars=1501)
    first = judgement(audit(prices, Momentum((5,)), LOW, ledger))
    assert first.trials == 1
    backtest(prices, CoinFlips(500, 5, 1), COSTS, ledger)
    second = judgement(audit(prices, Momentum((5,)), LOW, ledger))
    assert second.trials == 501
    for number in range(2):
        backtest(world(seed=9 + number), CoinFlips(500, 5, 2), COSTS, ledger)
    third = judgement(audit(prices, Momentum((5,)), LOW, ledger))
    assert third.trials == 1501
    one, two, three = (values(found) for found in (first, second, third))
    for name in (MethodName.REALITY_CHECK, MethodName.DEFLATED_SHARPE):
        assert two[name] > 10 * one[name]
        assert three[name] > two[name]
    # Each other market is one more chance to be lucky.
    assert three[MethodName.REALITY_CHECK] == pytest.approx(
        min(1, 3 * two[MethodName.REALITY_CHECK])
    )


@dataclasses.dataclass(frozen=True)
class Resized:
    """The same position in many sizes."""

    variants: int
    name: str = "resized"

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        sizes = np.linspace(1, 0.1, self.variants)[first:last, None]
        found: Floats = Momentum((5,)).signals(bars, 0, 1) * sizes
        return found


def test_the_trials_cannot_be_watered_down(tmp_path: Path) -> None:
    """The winner again in 900 sizes, after a hundred others were tried."""
    found = []
    for variants in (1, 901):
        ledger = Ledger.new(tmp_path / f"{variants}.ledger")
        backtest(world(sharpe=2), CoinFlips(100, 5, 0), LOW, ledger)
        found.append(judgement(audit(world(sharpe=2), Resized(variants), LOW, ledger)))
    one, many = map(values, found)
    assert one[MethodName.REALITY_CHECK] > 0.05
    for name in (MethodName.REALITY_CHECK, MethodName.DEFLATED_SHARPE):
        assert many[name] == pytest.approx(one[name], rel=1e-3)
    assert found[1].conclusion is Conclusion.LUCK


def crash_after(calls: int, work: Callable[..., Floats]) -> Callable[..., Floats]:
    left = iter([work] * calls)

    def worked(*given: object) -> Floats:
        for one in left:
            return one(*given)
        raise ZeroDivisionError

    return worked


def test_a_trial_without_a_result_counts(ledger: Ledger, monkeypatch: pytest.MonkeyPatch) -> None:
    """After a crash the ledger has the trial, and nobody knows how good it was."""
    prices = world(sharpe=3)
    first = values(judgement(audit(prices, Momentum((5,)), LOW, ledger)))
    with monkeypatch.context() as patch:
        # Buy-and-hold is measured first, and it is no trial.
        patch.setattr("fluke.engine.run._run", crash_after(1, run._run))
        with pytest.raises(ZeroDivisionError):
            backtest(prices, CoinFlips(9, 5, 1), LOW, ledger)
    second = values(judgement(audit(prices, Momentum((5,)), LOW, ledger)))
    assert second[MethodName.REALITY_CHECK] == pytest.approx(10 * first[MethodName.REALITY_CHECK])


def test_evidence_refuses_a_ledger_that_did_not_make_it(tmp_path: Path) -> None:
    """The other ledger knows the best variant, but not the 900 that were tried before it."""
    honest, short = (Ledger.new(tmp_path / name) for name in ("honest", "short"))
    prices = world(sharpe=2)
    backtest(prices, CoinFlips(900, 5, 0), LOW, honest)
    results, free, report = parts(prices, honest)
    parts(prices, short)
    Evidence(results, free, report, honest)
    with pytest.raises(RefusedError) as refused:
        Evidence(results, free, report, short)
    assert refused.value.reason is Reason.NOT_IN_LEDGER


def test_costs_that_nobody_paid_are_none(ledger: Ledger) -> None:
    """Slippage follows the last moves, and at the first bar there are none."""
    long = SingleRule(lambda bars: np.ones(len(bars)), "long")
    costs = CostModel(fee=0, spread=0, slippage=0.1)
    found = audit(world(), long, costs, ledger)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.NO_COSTS


def test_a_flat_market_gives_no_verdict(ledger: Ledger) -> None:
    whole = world()
    flat = dataclasses.replace(
        whole, bars=Bars.from_closes(whole.bars.time, np.full(1501, 100.0)), truth=None
    )

    def late(bars: Bars) -> Floats:
        return np.where(np.arange(len(bars)) >= 1000, 1.0, 0.0)

    found = audit(flat, SingleRule(late, "late"), LOW, ledger)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.NOTHING_TO_JUDGE


def test_the_final_period_is_new_only_once(ledger: Ledger) -> None:
    whole = world(sharpe=3, bars=2001)
    rule = Momentum((5,))
    first, second = (
        judgement(audit(start(whole, 1501), rule, LOW, ledger, final=whole)) for _ in range(2)
    )
    assert (first.final_openings_before, second.final_openings_before) == (0, 1)
    assert (first.final_known, second.final_known) == (0, 1)
    assert first.final_opened is not None
    assert first.trials == second.trials == 1, "opening it is no new trial"
    assert values(first)[MethodName.NEW_DATA] < 0.05
    # The variant showed it when the bars were new, and nothing is computed a second time.
    assert values(second)[MethodName.NEW_DATA] == values(first)[MethodName.NEW_DATA]
    assert "They were not new" in second.steps[-1].says
    # Another variant cannot show anything with them, however good it is.
    other = judgement(audit(start(whole, 1501), Momentum((6,)), LOW, ledger, final=whole))
    assert values(other)[MethodName.NEW_DATA] == 1
    assert other.conclusion is Conclusion.LUCK
    assert len(Ledger(ledger.path).openings) == 3


def test_a_stopped_evaluation_goes_on_under_its_opening(
    ledger: Ledger, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    whole = world(sharpe=3, bars=2001)
    rule = Momentum((5, 20))

    def judged(book: Ledger, costs: CostModel = LOW) -> Judgement:
        return judgement(audit(start(whole, 1501), rule, costs, book, final=whole))

    def stop(*_: object) -> Floats:
        raise KeyboardInterrupt

    undisturbed = judged(Ledger.new(tmp_path / "undisturbed.ledger"))
    with monkeypatch.context() as patch:
        patch.setattr("fluke.honesty.final.net_returns", stop)
        with pytest.raises(KeyboardInterrupt):
            judged(ledger)
    assert len(ledger.openings) == 1
    again = judged(Ledger(ledger.path))
    assert values(again)[MethodName.NEW_DATA] == values(undisturbed)[MethodName.NEW_DATA] < 0.05
    assert again.conclusion == undisturbed.conclusion
    assert again.steps == undisturbed.steps
    assert again.final_openings_before == 0
    assert len(ledger.openings) == 1
    # It came to an outcome now, so another call is another look.
    judged(ledger)
    assert len(ledger.openings) == 2


def test_only_the_same_evaluation_goes_on(ledger: Ledger, monkeypatch: pytest.MonkeyPatch) -> None:
    whole = world(sharpe=3, bars=2001)
    known = start(whole, 1501)

    def stop(*_: object) -> Floats:
        raise KeyboardInterrupt

    def judged(rule: Momentum, costs: CostModel) -> Judgement:
        return judgement(audit(known, rule, costs, ledger, final=whole))

    with monkeypatch.context() as patch:
        patch.setattr("fluke.honesty.final.net_returns", stop)
        with pytest.raises(KeyboardInterrupt):
            judged(Momentum((5,)), LOW)
    dear = CostModel(fee=2 * LOW.fee + 0.0001, spread=LOW.spread, slippage=LOW.slippage)
    for count, (rule, costs) in enumerate([(Momentum((6,)), LOW), (Momentum((5,)), dear)], 2):
        found = judged(rule, costs)
        assert len(ledger.openings) == count
        assert values(found)[MethodName.NEW_DATA] == 1, "the bars are not new any more"


def test_what_was_searched_is_not_new(ledger: Ledger) -> None:
    whole = world(sharpe=3, bars=2001)
    renamed = dataclasses.replace(whole, name="another name", bars=whole.bars[300:], truth=None)
    assert judgement(audit(renamed, Momentum((5,)), LOW, ledger)).final_opened is None
    found = judgement(audit(start(whole, 1501), Momentum((5,)), LOW, ledger, final=whole))
    assert found.final_known == 1
    assert found.conclusion is Conclusion.LUCK
    assert values(found)[MethodName.NEW_DATA] == 1


def test_a_bad_end_is_not_forgotten(ledger: Ledger) -> None:
    whole = world(sharpe=3, bars=2001)
    turned = np.concatenate([whole.bars.close[:1501], world(seed=5, bars=500).bars.close])
    turned[1501:] *= turned[1500] / turned[1501]
    whole = dataclasses.replace(whole, bars=Bars.from_closes(whole.bars.time, turned), truth=None)
    searched, rule = start(whole, 1501), Momentum((5,))
    assert judgement(audit(searched, rule, LOW, ledger)).conclusion is Conclusion.NOT_LUCK_ALONE
    bad = judgement(audit(searched, rule, LOW, ledger, final=whole))
    assert values(bad)[MethodName.NEW_DATA] > 0.05
    # Leaving it out does not help, neither for this variant nor for the next one.
    for later in (rule, Momentum((4,))):
        again = judgement(audit(searched, later, LOW, ledger))
        assert values(again)[MethodName.NEW_DATA] >= values(bad)[MethodName.NEW_DATA]
        assert again.conclusion is Conclusion.LUCK
        assert again.final_opened == bad.final_opened
        assert again.steps[-1].after is None
        assert Judgement.model_validate_json(again.model_dump_json()) == again


def test_the_opening_comes_before_the_first_look(ledger: Ledger) -> None:
    whole = world(sharpe=3, bars=2001)
    openings = []

    def curious(bars: Bars) -> Floats:
        if len(bars) > 1501:
            openings.append(len(Ledger(ledger.path).openings))
            raise RuntimeError("I have seen it")
        found: Floats = Momentum((5,)).signals(bars, 0, 1)[0]
        return found

    rule = SingleRule(curious, "curious")
    with pytest.raises(RuntimeError):
        audit(start(whole, 1501), rule, LOW, ledger, final=whole)
    assert openings == [1]
    found = judgement(audit(start(whole, 1501), rule, LOW, ledger))
    assert found.conclusion is Conclusion.LUCK
    assert values(found)[MethodName.NEW_DATA] == 1


def test_the_final_period_must_continue_the_search(ledger: Ledger) -> None:
    whole = world(bars=2001)
    for wrong in (world(bars=2001, seed=1), start(whole, 1550), start(whole, 1501)):
        with pytest.raises(ValueError, match="final"):
            audit(start(whole, 1501), Momentum((5,)), LOW, ledger, final=wrong)
    assert ledger.trials() == 0


def test_the_final_period_of_something_else_is_refused(ledger: Ledger, tmp_path: Path) -> None:
    whole = world(bars=2001)
    results, free, report = parts(start(whole, 1501), ledger)
    evidence = Evidence(results, free, report, ledger)
    chosen = judge(evidence).variant
    rule = Momentum((2, 5))
    judge(evidence, open_final_period(whole, 1501, rule, chosen, LOW, ledger))
    for wrong in (
        open_final_period(whole, 1501, rule, 1 - chosen, LOW, ledger),
        open_final_period(whole, 1501, rule, chosen, FREE, ledger),
        open_final_period(whole, 1500, rule, chosen, LOW, ledger),
        open_final_period(whole, 1501, Momentum((5, 2)), chosen, LOW, ledger),
    ):
        with pytest.raises(ValueError, match="belongs to another"):
            judge(evidence, wrong)
    other = Ledger.new(tmp_path / "other.ledger")
    with pytest.raises(ValueError, match="in another study"):
        judge(evidence, open_final_period(whole, 1501, rule, chosen, LOW, other))
    with pytest.raises(ValueError, match="needs 100"):
        open_final_period(start(whole, 1503), 1501, rule, chosen, LOW, other)
    assert len(other.openings) == 1


def test_the_final_period_shows_no_later_bars_to_the_strategy(ledger: Ledger) -> None:
    """A rule that is honest during the search and looks ahead as soon as there are more bars."""
    whole = world(bars=2001)

    def waits(bars: Bars) -> Floats:
        result: Floats = Momentum((5,)).signals(bars, 0, 1)[0].copy()
        if len(bars) > 1501:
            result[1500:-1] = np.sign(np.diff(bars.close))[1500:]
        return result

    rule = SingleRule(waits, "waits")
    found = open_final_period(whole, 1501, rule, 0, LOW, ledger)
    honest = open_final_period(whole, 1501, Momentum((5,)), 0, LOW, ledger)
    np.testing.assert_array_equal(found.returns, honest.returns)
    everything = backtest(whole, rule, LOW, ledger, keep_returns=True)
    assert everything.returns is not None
    assert everything.returns[0, 1500:].mean() > 5 * abs(found.returns.mean())


def test_a_variant_must_be_the_same_alone(ledger: Ledger) -> None:
    class Moody:
        name, variants = "moody", 2

        def signals(self, bars: Bars, first: int, last: int) -> Floats:
            both = Momentum((2, 5)).signals(bars, first, last)
            return both if last - first == 2 else -both

    whole = world(bars=2001)
    with pytest.raises(StrategyError, match="alone"):
        open_final_period(whole, 1501, Moody(), 1, LOW, ledger)
    assert not ledger.openings


def test_disagreement_is_shown(ledger: Ledger) -> None:
    """Weak skill of many bars: the methods do not all say the same."""
    found = [
        judgement(audit(world(sharpe=2, seed=seed), Momentum(tuple(range(1, 21))), LOW, ledger))
        for seed in range(6)
    ]
    assert any(one.disagreement for one in found)
    for one in found:
        opinions = {method.against_luck for method in one.methods}
        assert one.disagreement == (len(opinions) == 2)
        decides = [method.against_luck for method in one.methods if method.decides]
        assert (one.conclusion is Conclusion.NOT_LUCK_ALONE) == all(decides)


def test_a_verdict_survives_json(ledger: Ledger) -> None:
    found = judgement(audit(world(), Momentum((5,)), LOW, ledger))
    assert Judgement.model_validate_json(found.model_dump_json()) == found
