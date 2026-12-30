import numpy as np
import pytest
from scipy import signal as filters

from fluke.compiled import Floats
from fluke.data.bars import MAX_PRICE, MIN_PRICE, Bars
from fluke.data.futures import Future, with_future
from fluke.data.synthetic import Weather, World, market
from fluke.engine import StrategyError
from fluke.honesty.leakage import LeakReport, Method, Outcome, _places, look_for_leaks
from fluke.strategies import Breakouts, CoinFlips, SingleRule
from tests.leaks import CLEAN, LEAKING, Rule, next_bar
from tests.worlds import from_closes


def prices(weather: Weather, seed: int, bars: int = 1500) -> Bars:
    return market(World(weather=weather, bars=bars, seed=seed)).bars


def look(rule: Rule, bars: Bars, cuts: int = 20) -> LeakReport:
    return look_for_leaks(SingleRule(rule, "test"), bars, cuts=cuts)


@pytest.mark.parametrize("weather", [Weather.RANDOM_WALK, Weather.CLUSTERS])
@pytest.mark.parametrize("seed", [0, 1])
@pytest.mark.parametrize("name", list(LEAKING))
def test_finds_every_leak(name: str, seed: int, weather: Weather) -> None:
    report = look(LEAKING[name](), prices(weather, seed))
    assert report.outcome is Outcome.LEAK
    assert report.first is not None
    assert report.first.bar < report.first.known


@pytest.mark.parametrize("weather", list(Weather))
@pytest.mark.parametrize("seed", [0, 1])
@pytest.mark.parametrize("name", list(CLEAN))
def test_raises_no_false_alarm(name: str, seed: int, weather: Weather) -> None:
    report = look(CLEAN[name](), prices(weather, seed))
    assert report.outcome is Outcome.NOTHING_FOUND, report
    assert report.first is report.largest is None


def test_neither_method_finds_everything() -> None:
    bars = prices(Weather.RANDOM_WALK, 0)
    assert bars.returns().min() > -0.08
    assert look(LEAKING["avoids crashes"](), bars).found_by == (Method.REPLACED,)
    assert look(LEAKING["stops before the end"](), bars).found_by == (Method.TAKEN_AWAY,)


def test_names_the_first_bar_and_the_size() -> None:
    """The signal of bar 6 uses bar 9, and changes by 0.25."""

    def rule(bars: Bars) -> Floats:
        result = np.zeros(len(bars))
        if len(bars) > 9 and bars.close[9] > 0:
            result[6] = 0.25
        return result

    report = look_for_leaks(SingleRule(rule, "one"), from_closes(*range(1, 31)).bars, cuts=28)
    assert report.first is not None
    assert (report.first.variant, report.first.bar, report.first.size) == (0, 6, 0.25)
    assert 7 <= report.first.known <= 9


def test_names_the_variant_that_leaks(monkeypatch: pytest.MonkeyPatch) -> None:
    class Family:
        name = "family"
        variants = 7

        def signals(self, bars: Bars, first: int, last: int) -> Floats:
            rows = CoinFlips(7, 2, 0).signals(bars, first, last)
            if first <= 5 < last:
                rows[5 - first] = next_bar(bars)
            return rows

    bars = prices(Weather.RANDOM_WALK, 0, 300)
    monkeypatch.setattr("fluke.engine.run.BLOCK_BYTES", 8 * 300 * 3)
    report = look_for_leaks(Family(), bars, cuts=10)
    assert report.first is not None
    assert report.largest is not None
    assert report.first.variant == report.largest.variant == 5


def test_random_signals_without_a_seed_are_called_unrepeatable() -> None:
    random = np.random.default_rng(0)
    report = look(lambda bars: random.uniform(-1, 1, len(bars)), prices(Weather.CLUSTERS, 0))
    assert report.outcome is Outcome.UNREPEATABLE
    assert report.first is None


def test_known_blind_spots() -> None:
    """Leaks that the detector misses, as its document says. No result may be called clean."""
    bars = prices(Weather.RANDOM_WALK, 0)

    def waits_for_a_rare_size(bars: Bars) -> Floats:
        """Looks ahead only if the next move lies in a band that never occurs here."""
        returns = bars.returns()
        return np.append(np.where(np.abs(returns - 0.3) < 1e-6, 1.0, 0.0), 0.0)

    known = np.append(np.sign(bars.returns()), 0.0)

    def knows_the_series_from_outside(bars: Bars) -> Floats:
        """Written down with the whole series at hand, so no answer depends on the given bars."""
        return known[: len(bars)]

    for rule in (waits_for_a_rare_size, knows_the_series_from_outside):
        assert look(rule, bars, 50).outcome is Outcome.NOTHING_FOUND
    assert set(Outcome) == {"leak", "unrepeatable", "uncheckable", "nothing-found"}


def test_says_if_a_strategy_never_moves() -> None:
    assert look(lambda bars: np.zeros(len(bars)), prices(Weather.CLUSTERS, 0)).changes == 0


def test_what_a_strategy_cannot_answer_is_an_error() -> None:
    def fails(bars: Bars) -> Floats:
        result: Floats = bars.close[1500] * np.zeros(len(bars))
        return result

    with pytest.raises(StrategyError, match="failed with all 1500 bars: IndexError"):
        look(fails, prices(Weather.CLUSTERS, 0))


def test_too_few_comparisons_are_never_called_clean() -> None:
    bars = prices(Weather.CLUSTERS, 0)
    ends = bars.close[-1]

    def needs_everything(bars: Bars) -> Floats:
        result: Floats = bars.close[1499] * np.zeros(len(bars))
        return result

    def refuses_other_futures(bars: Bars) -> Floats:
        if len(bars) == 1500 and bars.close[-1] != ends:
            raise SystemExit(0)
        return np.zeros(len(bars))

    for rule in (needs_everything, refuses_other_futures):
        report = look(rule, bars)
        assert report.outcome is Outcome.UNCHECKABLE
        assert report.failed > 0
        assert report.problem is not None
        assert "failed with the first" in report.problem
    assert "an invented future (rise): SystemExit" in str(report.problem)


def test_a_failure_with_another_future_hides_no_leak() -> None:
    def leaks_and_fails(bars: Bars) -> Floats:
        if bars.returns().max() > 5:
            raise ValueError("There is no such move")
        return LEAKING["scaled over everything"]()(bars)

    report = look(leaks_and_fails, prices(Weather.CLUSTERS, 0))
    assert report.outcome is Outcome.LEAK
    assert report.failed > 0


def test_what_is_no_signal_is_counted_on_its_own() -> None:
    def not_a_number_when_short(bars: Bars) -> Floats:
        return np.full(len(bars), np.nan if len(bars) == 2 else 0.0)

    report = look_for_leaks(
        SingleRule(not_a_number_when_short, "x"), from_closes(1, 2, 3, 2).bars, cuts=4
    )
    assert (report.failed, report.invalid) == (0, 1)
    assert report.problem is not None
    assert "has the signal nan" in report.problem


def test_asks_for_as_many_variants_as_the_engine() -> None:
    """A rule can take another path if it is asked for many variants at once."""

    class Family:
        name = "family"
        variants = 1000

        def signals(self, bars: Bars, first: int, last: int) -> Floats:
            rows = np.zeros((last - first, len(bars)))
            return rows + next_bar(bars) if last - first >= 128 else rows

    assert look_for_leaks(Family(), prices(Weather.CLUSTERS, 0), cuts=50).outcome is Outcome.LEAK


def test_dice_that_agree_by_chance_are_no_leak() -> None:
    bars = prices(Weather.CLUSTERS, 0, 200)
    for seed in range(20):
        random = np.random.default_rng(seed)

        class Side:
            """Not copied, so that every call throws again."""

            name = "side"
            variants = 1

            def __deepcopy__(self, memo: object) -> "Side":
                return self

            def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
                return np.full((1, len(bars)), random.choice([-1.0, 1.0]))  # noqa: B023

        report = look_for_leaks(Side(), bars, cuts=5)
        assert report.outcome is Outcome.UNREPEATABLE, seed


def test_one_random_variant_does_not_hide_the_leak_of_another() -> None:
    random = np.random.default_rng(0)

    class Family:
        name = "family"
        variants = 3

        def __deepcopy__(self, memo: object) -> "Family":
            return self

        def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
            return np.stack([random.uniform(-1, 1, len(bars)), next_bar(bars), 0 * bars.close])

    report = look_for_leaks(Family(), prices(Weather.CLUSTERS, 0), cuts=5)
    assert (report.outcome, report.unrepeatable) == (Outcome.LEAK, 1)
    assert report.first is not None
    assert report.first.variant == 1


def test_every_run_gets_a_strategy_that_remembers_nothing() -> None:
    """A memory outside of the strategy can only be reset by whoever loads it."""
    memory: list[Floats] = []

    def filled_once(bars: Bars) -> Floats:
        if not memory:
            memory.append(LEAKING["scaled over everything"]()(bars))
        result = np.zeros(len(bars))
        known = min(len(bars), len(memory[0]))
        result[:known] = memory[0][:known]
        return result

    def fresh() -> SingleRule:
        memory.clear()
        return SingleRule(filled_once, "x")

    bars = prices(Weather.CLUSTERS, 0)
    assert look_for_leaks(fresh(), bars, cuts=5, fresh=fresh).outcome is Outcome.LEAK


def test_other_futures_have_the_class_of_the_bars() -> None:
    class MyBars(Bars):
        pass

    def by_class(bars: Bars) -> Floats:
        return np.full(len(bars), 1.0 if isinstance(bars, MyBars) else -1.0)

    plain = prices(Weather.CLUSTERS, 0, 100)
    mine = MyBars(plain.time, plain.open, plain.high, plain.low, plain.close, plain.volume)
    assert look(by_class, mine, 5).outcome is Outcome.NOTHING_FOUND


def test_cuts_before_and_after_the_largest_moves() -> None:
    close = [100.0] * 1000
    close[400:] = [200.0] * 600
    places = _places(from_closes(*close).bars, 20, 0)
    assert {1, 2, 400, 401} <= set(places)
    assert len(places) == 20


def test_places_do_not_fall_into_step_with_a_rule() -> None:
    """Many rules do something every so many bars, and leak only there."""
    for bars in (1500, 2100, 2520):
        known = np.array(_places(from_closes(*[100.0] * bars).bars, 100, 0))
        for period in range(5, 80):
            # A leak at 4 bars of each period, wherever it starts.
            found = [np.any((known + start) % period < 4) for start in range(period)]
            assert np.mean(found) > 0.9, (bars, period)


def test_moves_at_the_limit_can_be_invented_again() -> None:
    bars = from_closes(0.0007, 0.0007, 0.7, 0.7).bars
    for seed in range(200):
        with_future(bars, 2, Future.NOISE, seed)


def test_ties_can_look_like_a_leak_and_rounding_tells_them_apart() -> None:
    """The advice that the command gives."""
    bars = prices(Weather.CLUSTERS, 0)

    def share_of_rises(bars: Bars) -> Floats:
        rises = np.append(0.0, (bars.returns() > 0).astype(np.float64))
        result: Floats = filters.fftconvolve(rises, np.ones(10) / 10)[: len(bars)]
        return result

    def by_rounding(bars: Bars) -> Floats:
        return np.where(share_of_rises(bars) > 0.5, 1.0, -1.0)

    def rounded(bars: Bars) -> Floats:
        return np.where(np.round(share_of_rises(bars), 9) > 0.5, 1.0, -1.0)

    def leak(bars: Bars) -> Floats:
        return np.where(np.round(bars.close / bars.close.mean(), 9) > 1, 1.0, -1.0)

    assert look(by_rounding, bars).outcome is Outcome.LEAK
    assert look(rounded, bars).outcome is Outcome.NOTHING_FOUND
    assert look(leak, bars).outcome is Outcome.LEAK


def test_counts_the_short_series_that_a_strategy_cannot_use() -> None:
    """A leak is still found, and it is said how much was not tested."""

    def needs_much(bars: Bars) -> Floats:
        result: Floats = next_bar(bars) + 0 * bars.close[700]
        return result

    report = look(needs_much, prices(Weather.CLUSTERS, 0))
    assert report.outcome is Outcome.LEAK
    assert 0 < report.failed < 20
    assert look(next_bar, prices(Weather.CLUSTERS, 0)).failed == 0


def test_prints_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    def talks(bars: Bars) -> Floats:
        print(bars.close[0])  # noqa: T201
        return np.zeros(len(bars))

    look(talks, prices(Weather.CLUSTERS, 0, 100), 5)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("future", list(Future))
@pytest.mark.parametrize("last", [MIN_PRICE * 3, 100.0, MAX_PRICE / 3])
def test_another_future_leaves_the_past_alone(future: Future, last: float) -> None:
    bars = from_closes(*(last * (1 + t % 3 / 100) for t in range(30))).bars
    other = with_future(bars, 12, future, 0)
    assert other[:12].fingerprint() == bars[:12].fingerprint()
    assert (other.time == bars.time).all()
    assert (other.close[12:] != bars.close[12:]).any()
    assert np.isnan(other.volume).all(), "what the source did not give stays unknown"


def test_a_rise_and_a_fall_are_large_from_the_first_bar_on() -> None:
    bars = prices(Weather.CLUSTERS, 0, 50)
    assert with_future(bars, 20, Future.RISE, 0).returns()[19] == pytest.approx(6)
    assert with_future(bars, 20, Future.FALL, 0).returns()[19] == pytest.approx(1 / 7 - 1)
    assert with_future(bars, 20, Future.RISE, 0).volume[20:].min() > bars.volume.max()


def test_breakouts_and_the_seed_of_the_futures() -> None:
    bars = prices(Weather.REGIMES, 3)
    for seed in range(3):
        report = look_for_leaks(Breakouts((5, 50)), bars, cuts=15, seed=seed)
        assert report.outcome is Outcome.NOTHING_FOUND
