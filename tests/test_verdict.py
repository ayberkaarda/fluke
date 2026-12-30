import dataclasses
from pathlib import Path
from typing import get_args

import numpy as np
import pytest

from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine import CostModel, Results, backtest, open_final_period
from fluke.engine.run import UnauditedSignals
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


def test_point_in_time_changes_nothing_for_an_honest_rule() -> None:
    prices = world(bars=300)
    rule = Momentum((3, 7))
    np.testing.assert_array_equal(
        PointInTime(rule, 1).signals(prices.bars, 0, 1), rule.signals(prices.bars, 1, 2)
    )


def test_trials_that_are_not_shown_count_as_well(ledger: Ledger) -> None:
    """Whoever hands in only the best one of many does not get around the number of trials."""
    prices = world(sharpe=2, bars=1501)
    first = judgement(audit(prices, Momentum((5,)), LOW, ledger))
    assert first.trials == 1
    backtest(prices, CoinFlips(500, 5, 1), COSTS, ledger)
    backtest(world(seed=9), CoinFlips(500, 5, 2), COSTS, ledger)
    second = judgement(audit(prices, Momentum((5,)), LOW, ledger))
    assert second.trials == 1001
    values = [{m.name: m.value for m in found.methods} for found in (first, second)]
    for name in (MethodName.REALITY_CHECK, MethodName.DEFLATED_SHARPE):
        assert values[1][name] > 10 * values[0][name]


def test_the_final_period_is_new_only_once(ledger: Ledger) -> None:
    whole = world(sharpe=3, bars=2001)
    rule = Momentum((5,))
    first, second = (
        judgement(audit(start(whole, 1501), rule, LOW, ledger, final=whole)) for _ in range(2)
    )
    assert (first.final_openings_before, second.final_openings_before) == (0, 1)
    assert first.final_opened is not None
    assert first.trials == second.trials == 1, "opening it is no new trial"
    p = [next(m.value for m in f.methods if m.name is MethodName.NEW_DATA) for f in (first, second)]
    assert p[1] == pytest.approx(min(1, 2 * p[0]))
    assert "They were not new" in second.steps[-1].says
    # A reader that comes later sees it as well.
    assert (
        Ledger(ledger.path).open_final(market="m", market_key="k", strategy="s", variant=0).earlier
        == 2
    )


def test_the_final_period_must_continue_the_search(ledger: Ledger) -> None:
    whole = world(bars=2001)
    for wrong in (world(bars=2001, seed=1), start(whole, 1550), start(whole, 1501)):
        with pytest.raises(ValueError, match="final"):
            audit(start(whole, 1501), Momentum((5,)), LOW, ledger, final=wrong)
    assert ledger.trials() == 0


def test_the_final_period_of_something_else_is_refused(ledger: Ledger) -> None:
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


def test_a_leak_that_only_the_final_bars_show(ledger: Ledger) -> None:
    whole = world(bars=2001)

    def waits(bars: Bars) -> Floats:
        result = np.sign(bars.close - bars.open)
        if len(bars) > 1501:
            result[1000] = -result[1000] or 1.0
        return result

    found = audit(start(whole, 1501), SingleRule(waits, "x"), LOW, ledger, final=whole)
    assert isinstance(found, NoVerdict)
    assert found.reason is Reason.LEAK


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
