import numpy as np
import pytest

from fluke.compiled import Floats
from fluke.data.bars import MAX_PRICE, MIN_PRICE, Bars
from fluke.data.futures import Future, with_future
from fluke.data.synthetic import Weather, World, market
from fluke.engine import StrategyError
from fluke.honesty.leakage import LeakReport, Method, Outcome, look_for_leaks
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
    monkeypatch.setattr("fluke.honesty.leakage.BLOCK_BYTES", 8 * 300 * 10 * 3)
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
    assert set(Outcome) == {"leak", "unrepeatable", "nothing-found"}


def test_says_if_a_strategy_never_moves() -> None:
    assert look(lambda bars: np.zeros(len(bars)), prices(Weather.CLUSTERS, 0)).changes == 0


def test_what_a_strategy_cannot_answer_is_an_error() -> None:
    def fails(bars: Bars) -> Floats:
        result: Floats = bars.close[1500] * np.zeros(len(bars))
        return result

    def needs_everything(bars: Bars) -> Floats:
        result: Floats = bars.close[1499] * np.zeros(len(bars))
        return result

    for rule, message in (
        (fails, "failed with 1500 bars: IndexError"),
        (needs_everything, "works with all 1500 bars only"),
    ):
        with pytest.raises(StrategyError, match=message):
            look(rule, prices(Weather.CLUSTERS, 0))


def test_counts_the_short_series_that_a_strategy_cannot_use() -> None:
    """A leak is still found, and it is said how much was not tested."""

    def needs_much(bars: Bars) -> Floats:
        result: Floats = next_bar(bars) + 0 * bars.close[700]
        return result

    report = look(needs_much, prices(Weather.CLUSTERS, 0))
    assert report.outcome is Outcome.LEAK
    assert 0 < report.skipped < 20
    assert look(next_bar, prices(Weather.CLUSTERS, 0)).skipped == 0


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
