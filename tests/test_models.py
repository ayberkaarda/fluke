"""The models find what was planted, and nothing where nothing is."""

import importlib
import inspect
import os
import pkgutil
import re
import subprocess
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pytest

import fluke.models
from fluke.compiled import Floats, Ints
from fluke.data.bars import Bars, Market
from fluke.data.nulls import permuted
from fluke.data.synthetic import (
    PlantedSignal,
    SignalKind,
    Weather,
    World,
    hourly_with_holes,
    market,
)
from fluke.engine import CostModel, backtest
from fluke.honesty.leakage import Outcome, look_for_leaks
from fluke.honesty.ledger import Ledger
from fluke.models import (
    Answer,
    DirectionReport,
    Forecasts,
    Plan,
    VolatilityModel,
    VolatilityReport,
    forecast_direction,
    forecast_volatility,
    learners,
)
from fluke.models.features import (
    NAMES,
    WARM_UP,
    LeakingFeatureError,
    check_features,
    features,
    regimes,
)
from fluke.models.volatility import _as_used, next_squares
from fluke.models.weeks import THRESHOLDS, forecast_weeks
from tests.worlds import COSTS, from_closes

SHORT = Plan(start=400, step=200, judged_from=600)


def made(
    weather: Weather,
    seed: int,
    bars: int = 3000,
    sharpe: float = 0.0,
    kind: SignalKind = SignalKind.MOMENTUM,
) -> Market:
    planted = None
    if sharpe:
        lookback = 1 if kind is SignalKind.HIDDEN else 20
        planted = PlantedSignal(kind=kind, bars=lookback, sharpe=sharpe)
    return market(World(weather=weather, bars=bars, seed=seed, signal=planted))


WEEKS = World(weather=Weather.REGIMES, bars=1001, seed=15, volatility=0.02, bars_per_year=52)


def direction(prices: Market, folder: Path, plan: Plan | None = None) -> DirectionReport:
    ledger = Ledger.new(folder / f"{prices.name}.direction")
    return forecast_direction(prices, COSTS, ledger, Forecasts(plan or Plan()))


def volatility(prices: Market, folder: Path, plan: Plan | None = None) -> VolatilityReport:
    return forecast_volatility(prices, Ledger.new(folder / f"{prices.name}.volatility"), plan)


@pytest.mark.parametrize("weather", list(Weather))
def test_the_features_pass_the_detector(weather: Weather) -> None:
    bars = made(weather, 1, 1000).bars
    report = check_features(features, bars)
    assert report.outcome is Outcome.NOTHING_FOUND
    assert report.variants == len(NAMES)
    assert np.isfinite(features(bars)[WARM_UP:]).all()


def test_the_features_pass_with_missing_hours() -> None:
    assert check_features(features, hourly_with_holes(1000, 3).bars).failed == 0


def leaking(bars: Bars) -> Floats:
    """The usual features, one of them scaled with the whole series."""
    values = features(bars)
    values[:, 3] /= np.nanmax(np.abs(values[:, 3]))
    return values


def test_no_model_learns_from_features_that_look_ahead(tmp_path: Path) -> None:
    prices = made(Weather.CLUSTERS, 2, 800)
    ledger = Ledger.new(tmp_path / "ledger")
    with pytest.raises(LeakingFeatureError, match="feature 3"):
        forecast_direction(prices, COSTS, ledger, Forecasts(SHORT, make=leaking))
    with pytest.raises(LeakingFeatureError, match="feature 3"):
        forecast_volatility(prices, ledger, SHORT, make=leaking)
    assert ledger.trials() == 0


def test_the_engine_itself_refuses_features_that_look_ahead(tmp_path: Path) -> None:
    """Without the comfortable function, and with any of the models."""
    prices = made(Weather.CLUSTERS, 2, 800)
    ledger = Ledger.new(tmp_path / "ledger")
    for answer in tuple(Answer)[3:]:
        with pytest.raises(LeakingFeatureError, match="feature 3"):
            backtest(prices, Forecasts(SHORT, (answer,), make=leaking), COSTS, ledger)
    assert ledger.trials() == 0
    # The baselines use no features.
    backtest(prices, Forecasts(SHORT, tuple(Answer)[:3], make=leaking), COSTS, ledger)
    assert ledger.trials() == 3


def test_the_whole_way_of_the_models_passes_the_detector() -> None:
    """Learning, choosing the trees and calibrating, all with the future taken away."""
    bars = made(Weather.REGIMES, 3, 900, sharpe=8).bars
    report = look_for_leaks(Forecasts(SHORT), bars, cuts=12)
    assert report.outcome is Outcome.NOTHING_FOUND, report
    assert report.changes > 200


def test_volatility_forecasts_do_not_know_the_future(tmp_path: Path) -> None:
    prices = made(Weather.CLUSTERS, 4, 1000)
    whole = volatility(prices, tmp_path, SHORT)
    for known in (650, 851):
        part = Market(f"first-{known}", prices.bars[:known], 252, prices.origin)
        short = volatility(part, tmp_path, SHORT)
        np.testing.assert_array_equal(short.forecasts, whole.forecasts[:, :known])
        np.testing.assert_array_equal(short.reach, whole.reach[:, :, :known])


def test_the_outcome_is_the_mean_of_the_next_squares() -> None:
    bars = from_closes(1.0, 2.0, 1.0, 1.5, 1.5).bars
    np.testing.assert_allclose(next_squares(bars, 2), [0.625, 0.25, 0.125, np.nan, np.nan])


def test_planted_storms_are_forecast(tmp_path: Path) -> None:
    """In a world with regimes everything that learns beats the mean, and the last value loses."""
    rows = [
        np.nanmean(volatility(made(Weather.REGIMES, seed), tmp_path).losses, axis=1)
        for seed in range(20, 25)
    ]
    gain = np.mean(rows, axis=0) - np.mean(rows, axis=0)[0]
    models = list(VolatilityModel)
    for model in (VolatilityModel.AVERAGE, VolatilityModel.HAR, VolatilityModel.BOOSTED):
        assert gain[models.index(model)] < -0.15, model


def test_no_storms_are_found_where_there_are_none(tmp_path: Path) -> None:
    rows = [
        np.nanmean(volatility(made(Weather.RANDOM_WALK, seed), tmp_path).losses, axis=1)
        for seed in range(30, 34)
    ]
    gain = np.mean(rows, axis=0) - np.mean(rows, axis=0)[0]
    # The mean is the truth here. What learns can only lose, and should lose little.
    assert (gain[1:] > -0.002).all()
    assert gain[-1] < 0.03


def test_ranges_hold_in_a_world_that_changes(tmp_path: Path) -> None:
    held, plain = [], []
    for seed in range(40, 43):
        report = volatility(made(Weather.HEAVY_TAILS, seed), tmp_path)
        held.append(report.held(report.reach).mean(axis=2))
        plain.append(report.held(report.normal).mean(axis=2))
    np.testing.assert_allclose(
        np.mean(held, axis=0), np.tile(report.levels, (len(VolatilityModel), 1)), atol=0.02
    )
    # The normal distribution with the last value as its size holds far too little.
    assert np.mean(plain, axis=0)[1, 2] < 0.85


def test_a_strong_planted_signal_is_found(tmp_path: Path) -> None:
    reports = [direction(made(Weather.CLUSTERS, s, sharpe=4), tmp_path) for s in range(50, 53)]
    right = np.mean([report.right() for report in reports], axis=0)
    answers = list(Answer)
    for answer in (Answer.LOGISTIC, Answer.BOOSTED, Answer.BOOSTED_SURE):
        assert right[answers.index(answer)] > 0.55, answer
    assert right[0] < 0.53
    assert np.mean([report.answered()[-1] for report in reports]) > 0.6


@pytest.mark.parametrize("world", ["none", "permuted", "hidden"])
def test_nothing_is_found_where_nothing_is(world: str, tmp_path: Path) -> None:
    right, answered = [], []
    for seed in range(60, 64):
        if world == "none":
            prices = made(Weather.CLUSTERS, seed)
        elif world == "hidden":
            prices = made(Weather.CLUSTERS, seed, sharpe=4, kind=SignalKind.HIDDEN)
        else:
            # Not momentum: its prices drift far away, and the mean return survives in any order.
            source = made(Weather.CLUSTERS, seed, sharpe=4, kind=SignalKind.REVERSAL)
            prices = permuted(source, seed)
        report = direction(prices, tmp_path)
        right.append(report.right()[5])
        answered.append(report.answered()[-1])
    # Four markets with 1,500 judged bars each: a standard error of 0.0065.
    assert abs(np.mean(right) - 0.5) < 0.02
    assert np.mean(answered) < 0.3


def test_every_way_to_answer_is_a_trial_before_its_result(tmp_path: Path) -> None:
    prices = made(Weather.CLUSTERS, 5, 900)
    ledger = Ledger.new(tmp_path / "ledger")
    first = forecast_direction(prices, COSTS, ledger, Forecasts(SHORT))
    assert first.results.trials == ledger.trials() == len(Answer)
    assert ledger.knows(prices.bars.fingerprint(), first.results.trial_keys)
    # Other settings are other trials, and the same ones are not counted twice.
    forecast_direction(prices, COSTS, ledger, Forecasts(SHORT))
    assert ledger.trials() == len(Answer)
    forecast_direction(prices, COSTS, ledger, Forecasts(SHORT, sure=0.5))
    assert ledger.trials() == len(Answer) + 2
    assert forecast_volatility(prices, ledger, SHORT).trials == len(Answer) + 7


def test_no_public_way_to_a_comparison_goes_around_the_ledger() -> None:
    prices = made(Weather.CLUSTERS, 5, 900)
    for wrong in (None, "ledger"):
        with pytest.raises(TypeError, match="without a ledger"):
            forecast_direction(prices, COSTS, wrong)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="without a ledger"):
            forecast_volatility(prices, wrong)  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="without a ledger"):
            forecast_weeks(WEEKS, COSTS, wrong)  # type: ignore[arg-type]
    givers = set()
    for module in pkgutil.walk_packages(fluke.models.__path__, "fluke.models."):
        for name, value in vars(importlib.import_module(module.name)).items():
            if name.startswith("_") or not inspect.isfunction(value):
                continue
            signature = inspect.signature(value)
            if re.search(r"(Volatility|Direction|Weeks)Report", str(signature.return_annotation)):
                givers.add(name)
                assert signature.parameters["ledger"].default is inspect.Parameter.empty
    assert givers == {"forecast_direction", "forecast_volatility", "forecast_weeks"}


def test_a_signal_earns_the_next_bar(tmp_path: Path) -> None:
    prices = made(Weather.CLUSTERS, 6, 900)
    ledger = Ledger.new(tmp_path / "ledger")
    report = forecast_direction(prices, CostModel.none(), ledger, Forecasts(SHORT))
    assert report.results.returns is not None
    np.testing.assert_allclose(
        report.results.returns, report.signals[:, :-1] * prices.bars.returns(), atol=1e-15
    )
    assert (report.signals[:, : SHORT.start] == 0).all()


def test_the_page_gets_everything_and_it_fits_together(tmp_path: Path) -> None:
    ledger = Ledger.new(tmp_path / "weeks")
    found = forecast_weeks(WEEKS, COSTS, ledger)
    assert (found.seed, found.learned, found.first, len(found.weeks)) == (15, 700, 200, 300)
    close = market(WEEKS).bars.close
    for number, week in enumerate(found.weeks[::50]):
        t = 700 + 50 * number
        assert week.result == pytest.approx(close[t + 1] / close[t] - 1)
    for kept in found.coverage:
        place = found.levels.index(kept.promised)
        weeks = [week for week in found.weeks if kept.regime in ("all", week.regime)]
        assert kept.weeks == len(weeks)
        assert kept.kept == sum(abs(week.result) <= week.reach[place] for week in weeks)
    assert len(found.coverage) == 16
    for week in found.weeks:
        low, high = week.rise
        assert week.opinion == ("up" if low > 0.5 else "down" if high < 0.5 else "none")
        assert list(week.reach) == sorted(week.reach)
    given = [week for week in found.weeks if week.opinion != "none"]
    right = sum((week.opinion == "up") == (week.result > 0) for week in given)
    assert (found.opinions.answered, found.opinions.right) == (len(given), right)
    assert found.opinions in found.abstention
    assert [one.sure for one in found.abstention] == list(THRESHOLDS)
    assert found.always_up.right == sum(week.result > 0 for week in found.weeks)
    assert found.always_up.answered == found.every_week.answered == 300
    assert found.trials == ledger.trials() >= 5 + 4


THREADS = """
import hashlib, sys, tempfile
from pathlib import Path
import numpy as np
from fluke.data.synthetic import *
from fluke.honesty.ledger import Ledger
from fluke.models import *
from tests.worlds import COSTS
prices = market(World(weather="clusters", bars=900, seed=7))
plan = Plan(start=400, step=200, judged_from=600)
with tempfile.TemporaryDirectory() as folder:
    one = forecast_direction(prices, COSTS, Ledger.new(Path(folder) / "a"), Forecasts(plan))
    two = forecast_volatility(prices, Ledger.new(Path(folder) / "b"), plan)
digest = hashlib.sha256()
for array in (one.signals, one.results.returns, two.forecasts, two.reach):
    digest.update(array.tobytes())
print(digest.hexdigest())
"""


def test_1_and_12_threads_give_the_same_bits() -> None:
    found = set()
    for threads in ("1", "12"):
        names = ("NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")
        done = subprocess.run(  # noqa: S603 - this very interpreter
            [sys.executable, "-c", THREADS],
            env=os.environ | dict.fromkeys(names, threads),
            cwd=Path(__file__).parent.parent,
            capture_output=True,
            text=True,
            check=True,
        )
        found.add(done.stdout.strip())
    assert len(found) == 1
    assert len(found.pop()) == 64


def test_the_trees_are_the_same_with_12_threads(monkeypatch: pytest.MonkeyPatch) -> None:
    bars = made(Weather.REGIMES, 8, 3000).bars
    past, labels = features(bars)[WARM_UP:-5], next_squares(bars, 5)[WARM_UP:-5] * 1e4

    def score(rows: Ints, said: Floats) -> float:
        return float((np.log(said) + labels[rows] / said).mean())

    one = learners.boosted("gamma", past, labels, past, horizon=5, embargo=5, score=score)
    monkeypatch.setitem(learners.SETTINGS, "num_threads", 12)
    twelve = learners.boosted("gamma", past, labels, past, horizon=5, embargo=5, score=score)
    assert one[1] == twelve[1] > 0
    np.testing.assert_array_equal(one[0], twelve[0])


def test_no_trees_grow_on_noise() -> None:
    random = np.random.default_rng(9)
    past, labels = random.standard_normal((2000, 5)), (random.random(2000) < 0.5).astype(float)
    said, trees = learners.boosted(
        "binary",
        past,
        labels,
        past[:3],
        horizon=1,
        embargo=0,
        score=learners.likelihood(labels),
    )
    assert trees < 10
    np.testing.assert_allclose(said, labels.mean(), atol=0.02)


def test_the_trees_are_counted_by_the_loss_of_what_is_used() -> None:
    """The case of the review: the floor turns the better candidate into the worse one."""
    outcomes = np.array([0.00001, 0.04])
    rows, first, second = np.arange(2), np.array([0.00001, 0.02]), np.array([0.01, 0.04])
    used = _as_used(outcomes, np.ones(2), np.full(2, 0.01))
    raw = _as_used(outcomes, np.ones(2), np.zeros(2))
    assert raw(rows, first) < raw(rows, second)
    assert used(rows, first) > used(rows, second)
    # By hand: the forecasts 0.01 and 0.04.
    expected = (np.log(0.01) + 0.001 + np.log(0.04) + 1) / 2
    assert used(rows, second) == pytest.approx(expected)


def test_the_trees_are_counted_on_later_bars_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """The case of the review. The first column is the number of the bar, so that rows are known."""
    rows, whole = [], lgb.Dataset

    def seen(
        data: Floats,
        label: Floats,
        reference: lgb.Dataset | None = None,
        params: dict[str, object] | None = None,
    ) -> lgb.Dataset:
        rows.append(data[:, 0].astype(int))
        return whole(data, label, reference=reference, params=params)

    monkeypatch.setattr(lgb, "Dataset", seen)
    past = np.column_stack([np.arange(1000.0), np.random.default_rng(13).standard_normal(1000)])
    labels = (past[:, 1] > 0).astype(np.float64)
    score = learners.likelihood(labels)
    learners.boosted("binary", past, labels, past[:1], horizon=5, embargo=7, score=score)
    learned, tested = rows[0:10:2], rows[1:10:2]
    assert np.concatenate(tested).tolist() == list(range(500, 1000))
    for before, after in zip(learned, tested, strict=True):
        # The last label ends 7 bars before the first tested one.
        assert before.max() + 5 + 7 == after.min()


def test_the_number_of_trees_follows_the_score() -> None:
    """A score that punishes every step away from the mean keeps all trees out."""
    random = np.random.default_rng(12)
    past = random.standard_normal((1000, 3))
    labels = np.exp(past[:, 0])

    def lazy(rows: Ints, said: Floats) -> float:  # noqa: ARG001
        return float(said.std())

    said, trees = learners.boosted("gamma", past, labels, past, horizon=1, embargo=0, score=lazy)
    assert trees == 0
    np.testing.assert_allclose(said, labels.mean())


def test_the_regression_is_never_negative_and_finds_the_weights() -> None:
    random = np.random.default_rng(10)
    past = random.random((5000, 2))
    labels = 0.1 + 0.5 * past[:, 0] + 0.01 * random.standard_normal(5000)
    said = learners.weighted_regression(past, labels, np.ones(5000), np.array([[0, 0], [1, 1.0]]))
    np.testing.assert_allclose(said, [0.1, 0.6], atol=0.002)
    falling = learners.weighted_regression(past, 1 - past[:, 0], np.ones(5000), np.eye(2) * 9)
    assert (falling >= 0).all()


def test_the_model_is_never_read_from_a_file() -> None:
    """LightGBM can write outside its memory when it reads a crafted model."""
    for file in (Path(fluke.models.__file__).parent).glob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert not re.search(r"model_file|model_str|pickle|joblib|\bopen\(|save_model", text), file


def test_regimes_are_thirds_of_the_last_bars() -> None:
    found = regimes(made(Weather.CLUSTERS, 11, 3000).bars)[500:]
    shares = [float((found == regime).mean()) for regime in (0, 1, 2)]
    assert set(np.unique(found)) == {0, 1, 2}
    assert all(0.2 < share < 0.5 for share in shares)


def test_impossible_plans_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="calibration"):
        Plan(start=1000, judged_from=1050)
    # The case of the review: one bar would be left to learn from.
    with pytest.raises(ValueError, match="learn from 1 bars, not 200"):
        Plan(start=266, horizon=100, embargo=100, judged_from=466)
    prices = made(Weather.CLUSTERS, 12, 700)
    ledger = Ledger.new(tmp_path / "ledger")
    with pytest.raises(ValueError, match="plan needs"):
        forecast_direction(prices, COSTS, ledger)
    with pytest.raises(ValueError, match="plan needs"):
        forecast_volatility(prices, ledger)
    # A strategy with too few bars has no opinion.
    assert not Forecasts().signals(prices.bars, 0, 7).any()


def test_prices_that_never_move_give_no_opinion(tmp_path: Path) -> None:
    """The case of the review: not one bar with a move to learn from."""
    prices = from_closes(*[100.0] * 1700)
    report = direction(prices, tmp_path)
    assert not report.signals[1:].any()
    assert np.isnan(report.right()).all()
    assert report.answered().tolist() == [1, 0, 0, 0, 0, 0, 0]
    assert np.isfinite(volatility(prices, tmp_path).losses[:, 1500:1695]).all()


def test_answers_are_counted_over_all_bars_and_hits_over_moves(tmp_path: Path) -> None:
    close = np.array(made(Weather.CLUSTERS, 14, 1000).bars.close)
    close[600:] = np.where(np.arange(400) % 10 < 9, close[600], close[600] * 1.01)
    report = direction(from_closes(*close), tmp_path, SHORT)
    moved = ~np.isnan(report.rose[report.judged])
    assert 0.1 < moved.mean() < 0.3
    assert report.answered()[0] == 1
    # The last move is 0 in most bars, and then it is no answer.
    said = report.signals[1, report.judged]
    assert report.answered()[1] == np.mean(said != 0) < 0.3
    assert report.right()[0] == np.mean(report.rose[report.judged][moved])


def test_prices_that_stand_still_do_no_harm(tmp_path: Path) -> None:
    close = np.array(made(Weather.CLUSTERS, 13, 1000).bars.close)
    close[500:540] = close[500]
    close[700:730] = close[700]
    prices = from_closes(*close)
    report = volatility(prices, tmp_path, SHORT)
    assert np.isfinite(report.losses[:, report.judged]).all()
    assert np.isfinite(direction(prices, tmp_path, SHORT).right()).all()
