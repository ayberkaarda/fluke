"""Whether the stated truth of synthetic markets is true, also at the edges of the settings.

Every later error rate rests on it. Each figure is averaged over many independent seeds, and the
spread between the seeds gives its standard error. The seeds are fixed, so the tests cannot fail
by chance; five standard errors are the bound for a mean, and 1 % is what the documents promise.
"""

import math
from collections.abc import Callable

import numpy as np
import pytest

from fluke.compiled import Floats
from fluke.data.nulls import block_bootstrap, permuted
from fluke.data.synthetic import (
    Garch,
    PlantedSignal,
    Regimes,
    SignalKind,
    Weather,
    World,
    market,
)
from tests.worlds import from_closes

SEEDS = 200
BARS = 5000

WALK, CLUSTERS, TAILS, REGIMES = (
    Weather.RANDOM_WALK,
    Weather.CLUSTERS,
    Weather.HEAVY_TAILS,
    Weather.REGIMES,
)
WORLDS = {
    "walk": World(weather=WALK, bars=BARS, seed=0),
    "walk, wild": World(weather=WALK, bars=BARS, seed=0, volatility=0.05),
    "walk, tame": World(weather=WALK, bars=BARS, seed=0, volatility=1e-6),
    "clusters": World(weather=CLUSTERS, bars=BARS, seed=0),
    "clusters, wild": World(weather=CLUSTERS, bars=BARS, seed=0, volatility=0.02),
    "clusters, strong shocks": World(
        weather=CLUSTERS, bars=BARS, seed=0, volatility=0.02, garch=Garch(shock=0.3, memory=0.55)
    ),
    "clusters, shocks only": World(
        weather=CLUSTERS, bars=BARS, seed=0, volatility=0.02, garch=Garch(shock=0.5, memory=0)
    ),
    "clusters, long memory": World(
        weather=CLUSTERS, bars=BARS, seed=0, garch=Garch(shock=0.02, memory=0.975)
    ),
    "tails": World(weather=TAILS, bars=BARS, seed=0),
    "tails, almost 2": World(
        weather=TAILS, bars=BARS, seed=0, volatility=0.05, degrees_of_freedom=2.000001
    ),
    "tails, 100": World(weather=TAILS, bars=BARS, seed=0, volatility=0.05, degrees_of_freedom=100),
    "regimes": World(weather=REGIMES, bars=BARS, seed=0),
    "regimes, long": World(  # Few changes in one market, so it takes more and shorter ones.
        weather=REGIMES,
        bars=500,
        seed=0,
        regimes=Regimes(ratio=20, calm_bars=10_000, stormy_bars=10_000),
    ),
    "regimes, short": World(
        weather=REGIMES,
        bars=BARS,
        seed=0,
        volatility=0.05,
        regimes=Regimes(ratio=20, calm_bars=2, stormy_bars=2),
    ),
    "regimes, rare storms": World(
        weather=REGIMES,
        bars=BARS,
        seed=0,
        volatility=0.005,
        regimes=Regimes(ratio=20, calm_bars=1000, stormy_bars=2),
    ),
}


def over_seeds(measure: Callable[[int], float], count: int = SEEDS) -> tuple[float, float]:
    """The mean over the seeds and its standard error."""
    values = np.array([measure(seed) for seed in range(count)])
    return float(values.mean()), float(values.std(ddof=1) / math.sqrt(count))


def seeds(world: World) -> int:
    """The same number of bars in all, whatever the length of one market."""
    return SEEDS * BARS // world.bars


def returns(world: World, seed: int, signal: PlantedSignal | None = None) -> Floats:
    return market(world.model_copy(update={"seed": seed, "signal": signal})).bars.returns()


@pytest.mark.parametrize("name", list(WORLDS))
def test_the_volatility_is_the_stated_one(name: str) -> None:
    world = WORLDS[name]
    mean, error = over_seeds(lambda seed: float(np.mean(returns(world, seed) ** 2)), seeds(world))
    ratio, spread = mean / world.volatility**2, error / world.volatility**2
    assert abs(ratio - 1) < 0.02 + 5 * spread
    assert spread < 0.06, "the test is too weak to see anything"


@pytest.mark.parametrize("name", list(WORLDS))
def test_the_first_bar_is_as_volatile_as_all_others(name: str) -> None:
    """Otherwise the world would start in a state that is not its usual one."""
    world = WORLDS[name].model_copy(update={"bars": 2})
    first, error = over_seeds(lambda seed: float(returns(world, seed)[0] ** 2), 1500)
    assert abs(first / world.volatility**2 - 1) < 0.02 + 5 * error / world.volatility**2


@pytest.mark.parametrize("name", list(WORLDS))
@pytest.mark.parametrize("kind", list(SignalKind))
def test_the_oracle_reaches_the_stated_sharpe_ratio(name: str, kind: SignalKind) -> None:
    """The mean gain of the oracle in units of the volatility, against the stated ratio.

    The ratio of the whole population is the mean divided by the root of the mean square, not the
    average of the ratios of single markets, whose volatility differs.
    """
    sharpe, world = 5.0, WORLDS[name]
    planted = PlantedSignal(kind=kind, bars=1 if kind is SignalKind.HIDDEN else 20, sharpe=sharpe)
    gains, squares = [], []
    for seed in range(seeds(world)):
        prices = market(world.model_copy(update={"seed": seed, "signal": planted}))
        assert prices.truth is not None
        assert prices.truth.signal is not None
        assert prices.truth.sharpe == sharpe
        gain = prices.truth.signal[:-1] * prices.bars.returns()
        gains.append(gain.mean())
        squares.append(gain.var())
    deviation = math.sqrt(np.mean(squares))
    reached = np.mean(gains) / deviation * math.sqrt(252)
    # The errors of the mean and of the volatility both count.
    error = np.std(gains) / deviation * math.sqrt(252) / math.sqrt(len(gains))
    error += sharpe * np.std(squares) / np.mean(squares) / 2 / math.sqrt(len(gains))
    assert abs(reached - sharpe) < 0.01 * sharpe + 5 * error
    assert error < 0.15, "the test is too weak to see anything"


def looks_back(values: Floats) -> dict[str, float]:
    """Mean gains of simple rules on past returns, in units of the volatility."""
    past, following = values[:-1], values[1:]
    window = np.convolve(values, np.ones(20), "valid")[:-1]
    size = math.sqrt(np.mean(values**2))
    return {
        "last": float(np.mean(np.sign(past) * following)) / size,
        "month": float(np.mean(np.sign(window) * values[20:])) / size,
        "storm": float(np.mean((np.abs(past) > size) * following)) / size,
    }


@pytest.mark.parametrize("name", list(WORLDS))
@pytest.mark.parametrize("hidden", [False, True])
def test_the_past_says_nothing_about_the_next_return(name: str, hidden: bool) -> None:
    planted = PlantedSignal(kind=SignalKind.HIDDEN, bars=1, sharpe=5) if hidden else None
    gains = [
        looks_back(returns(WORLDS[name], seed, planted)) for seed in range(seeds(WORLDS[name]))
    ]
    for rule in gains[0]:
        values = np.array([gain[rule] for gain in gains])
        error = values.std(ddof=1) / math.sqrt(len(values))
        assert abs(values.mean()) < 5 * error, rule
        assert error < 0.002, "the test is too weak to see anything"


def test_the_signal_of_a_period_shows_in_the_past() -> None:
    """The reason why it is not called hidden."""
    planted = PlantedSignal(kind=SignalKind.PERIODS, bars=20, sharpe=5)
    mean, error = over_seeds(
        lambda seed: looks_back(returns(WORLDS["walk"], seed, planted))["month"]
    )
    assert mean > 10 * error


@pytest.mark.parametrize(
    "world",
    [
        World(weather=CLUSTERS, bars=10, seed=0, garch=Garch(shock=0.6, memory=0.0)),
        World(weather=CLUSTERS, bars=10, seed=0, garch=Garch(shock=0.5, memory=0.5)),
        World(weather=CLUSTERS, bars=10, seed=0, volatility=0.03),
        World(weather=REGIMES, bars=10, seed=0, volatility=0.05, regimes=Regimes(ratio=20)),
        World(
            weather=WALK,
            bars=10,
            seed=0,
            signal=PlantedSignal(kind=SignalKind.HIDDEN, bars=2, sharpe=1),
        ),
    ],
)
def test_refuses_settings_for_which_the_truth_would_not_hold(world: World) -> None:
    with pytest.raises(ValueError, match=r"GARCH needs|at most|must be 1"):
        market(world)


def test_permutations_are_fair_on_average_except_for_used_up_returns() -> None:
    """The gain of "same direction again", over many orders of 100 alternating returns."""
    closes = [100.0]
    for i in range(100):
        closes.append(closes[-1] * (1.02 if i % 2 else 0.98))
    prices = from_closes(*closes)

    def again(values: Floats) -> float:
        return float(np.mean(np.sign(values[:-1]) * values[1:])) / 0.02

    assert again(prices.bars.returns()) == pytest.approx(-1)
    mean, error = over_seeds(lambda seed: again(permuted(prices, seed).bars.returns()), 3000)
    assert abs(mean - -1 / 99) < 5 * error
    # Blocks keep the pattern inside of them, and only 1 of 10 places is a border.
    mean, error = over_seeds(
        lambda seed: again(block_bootstrap(prices, seed, 10).bars.returns()), 1000
    )
    assert abs(mean - -0.9) < 0.02 + 5 * error
