"""The best forecasts that can be made in a synthetic market, from knowledge that no model has.

They know the settings of the world and use the bars up to t only. No honest forecast of the
variance can be better on average, so they show how much there was to find.
"""

import math

import numpy as np

from fluke.compiled import Floats
from fluke.data import synthetic
from fluke.data.bars import Market
from fluke.data.synthetic import Weather, World


def _strength(world: World) -> float:
    """What the planted signal adds to or takes from each return."""
    if world.signal is None:
        return 0.0
    return world.signal.sharpe / math.sqrt(world.bars_per_year) * world.volatility


def shocks(world: World, made: Market) -> Floats:
    """The returns without the part that the planted signal added. The first bar has none: 0."""
    returns = np.append(0.0, made.bars.returns())
    if world.signal is not None:
        assert made.truth is not None  # noqa: S101
        assert made.truth.signal is not None  # noqa: S101
        returns[1:] -= _strength(world) * made.truth.signal[:-1]
    return returns


def expected_squares(world: World, made: Market, horizon: int) -> Floats:
    """What the mean of the next squared returns will be, as well as it can be known at each bar.

    A planted signal adds its strength squared, whatever its sign. The noise to come is not known,
    so nothing else is left of it on average.
    """
    planted = _strength(world) ** 2
    mean = world.volatility**2
    if world.weather is Weather.CLUSTERS:
        shock, memory = world.garch.shock, world.garch.memory
        # After a few hundred bars it does not matter where this starts.
        relative, ahead = 1.0, np.empty(len(made.bars))
        for t, move in enumerate(shocks(world, made)):
            relative = 1 - shock - memory + shock * move**2 / mean + memory * relative
            ahead[t] = relative
        fade = float(np.mean((shock + memory) ** np.arange(horizon)))
        return planted + mean * (1 + (ahead - 1) * fade)
    if world.weather is Weather.REGIMES:
        r = world.regimes
        calm, storm = synthetic._regime_scales(world)
        to_storm, to_calm = 1 / r.calm_bars, 1 / r.stormy_bars
        share = to_storm / (to_storm + to_calm)
        chance, chances = share, np.empty(len(made.bars))
        for t, move in enumerate(shocks(world, made)):
            if t:
                # The state changes before the move of the bar, and the move tells about the state.
                chance = chance * (1 - to_calm) + (1 - chance) * to_storm
                like_storm = math.exp(-0.5 * (move / storm) ** 2) / storm
                like_calm = math.exp(-0.5 * (move / calm) ** 2) / calm
                both = chance * like_storm + (1 - chance) * like_calm
                chance = chance * like_storm / both
            chances[t] = chance
        fade = float(np.mean((1 - to_storm - to_calm) ** np.arange(1, horizon + 1)))
        stormy = share + (chances - share) * fade
        return planted + calm**2 + stormy * (storm**2 - calm**2)
    return np.full(len(made.bars), planted + mean)


def storms(world: World) -> Floats:
    """1 for each bar whose own move happened in a storm, 0 for the others."""
    states = np.random.Generator(np.random.PCG64(synthetic._spawn(world.seed, 4)[1]))
    scale = synthetic._scale(world, states, world.bars + synthetic.WARM_UP)
    return (scale[synthetic.WARM_UP :] > world.volatility).astype(np.float64)
