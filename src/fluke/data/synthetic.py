"""Synthetic markets whose true answer is known.

The return of a bar is `strength * signal + volatility * noise`. The noise has mean zero and does
not depend on the signal, so without a planted signal no rule can expect to earn anything, and
with one the best rule that reads only the signal has exactly the stated Sharpe ratio.
"""

import math
from enum import StrEnum
from typing import Final

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from fluke.compiled import Floats, kernel
from fluke.data.bars import Bars, Market, Origin, Times, Truth

WARM_UP: Final = 500
"""Bars that are made and thrown away, so that every world starts in its usual state."""
MAX_SHOCK: Final = 0.5
"""Shocks are cut at this size on both sides, which keeps their mean at zero and prices positive."""
FIRST_PRICE: Final = 100.0
MAX_YEARS: Final = 5_000


class Weather(StrEnum):
    """How the size of the moves changes over time."""

    RANDOM_WALK = "random-walk"
    """Always the same size, normally distributed."""
    CLUSTERS = "clusters"
    """GARCH(1,1): large moves follow large moves."""
    HEAVY_TAILS = "heavy-tails"
    """Independent moves from Student's t distribution."""
    REGIMES = "regimes"
    """Calm and stormy periods that change at random."""


class SignalKind(StrEnum):
    """What the planted signal reads."""

    MOMENTUM = "momentum"
    """The sign of the move over the last bars. A rule can find it in the prices."""
    REVERSAL = "reversal"
    """The opposite of momentum."""
    HIDDEN = "hidden"
    """A coin that is thrown again after some bars. It cannot be found in past prices."""


class _Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class Garch(_Settings):
    """The variance of the next bar is a mix of its mean, the last shock and the last variance."""

    shock: float = Field(default=0.08, ge=0, lt=1)
    memory: float = Field(default=0.90, ge=0, lt=1)


class Regimes(_Settings):
    """Two states with a given mean length."""

    ratio: float = Field(default=3.0, ge=1, le=20)
    """The volatility in a storm divided by the one in a calm period."""
    calm_bars: float = Field(default=200.0, ge=2)
    stormy_bars: float = Field(default=50.0, ge=2)


class PlantedSignal(_Settings):
    """A signal of a chosen strength."""

    kind: SignalKind
    bars: int = Field(ge=1, le=WARM_UP)
    """How far momentum looks back, or how long a coin counts."""
    sharpe: float = Field(gt=0, le=20)
    """Annual Sharpe ratio before costs of a strategy that follows the signal exactly."""


class World(_Settings):
    """Everything that decides about a synthetic market."""

    weather: Weather
    bars: int = Field(ge=2, le=1_000_000)
    seed: int = Field(ge=0, lt=2**63)
    volatility: float = Field(default=0.01, gt=0, le=0.05)
    """Standard deviation of the return of one bar."""
    bars_per_year: float = Field(default=252.0, gt=0)
    signal: PlantedSignal | None = None
    garch: Garch = Garch()
    regimes: Regimes = Regimes()
    degrees_of_freedom: float = Field(default=4.0, gt=2, le=100)
    """Of Student's t distribution. The variance is infinite at 2."""


def market(world: World) -> Market:
    """Make the market of a world. The same world always gives the same market."""
    if world.garch.shock + world.garch.memory >= 1:
        raise ValueError("The shock and the memory of GARCH must add up to less than 1")
    if world.bars / world.bars_per_year > MAX_YEARS:
        raise ValueError(f"The market would last longer than {MAX_YEARS} years")
    # Every part has its own stream, so the noise stays the same when a signal is planted.
    streams = [np.random.Generator(np.random.PCG64(s)) for s in _spawn(world.seed, 4)]
    noise, states, coins, shapes = streams
    n = world.bars + WARM_UP

    shocks = _noise(world, noise, n)
    scale = _scale(world, states, n)
    planted = world.signal
    strength, sign, lookback, coin = 0.0, 1.0, 1, np.ones(n)
    if planted is not None:
        strength = planted.sharpe / math.sqrt(world.bars_per_year) * world.volatility
        if strength >= 1 - MAX_SHOCK:
            raise ValueError("The planted signal is too strong for so few bars per year")
        lookback = planted.bars
        if planted.kind is SignalKind.HIDDEN:
            throws = coins.integers(0, 2, n // lookback + 1) * 2.0 - 1.0
            coin, lookback = np.repeat(throws, lookback)[:n], 0
        elif planted.kind is SignalKind.REVERSAL:
            sign = -1.0
    garch = world.garch if world.weather is Weather.CLUSTERS else Garch(shock=0, memory=0)
    close, signal = _walk(shocks, scale, coin, strength, sign, lookback, garch.shock, garch.memory)
    close, signal = close[WARM_UP:], signal[WARM_UP:]
    if not close.min() > 1e-300:
        raise ValueError("The prices of this world fall to zero. Use fewer bars or calmer ones")

    truth = Truth(
        description=world.model_dump_json(),
        sharpe=0.0 if planted is None else planted.sharpe,
        signal=None if planted is None else signal,
    )
    return Market(
        name=f"synthetic-{world.weather}-{world.seed}",
        bars=_with_shape(close / close[0] * FIRST_PRICE, world, shapes),
        bars_per_year=world.bars_per_year,
        origin=Origin(source="synthetic", synthetic=True),
        truth=truth,
    )


def _spawn(seed: int, count: int) -> list[np.random.SeedSequence]:
    return np.random.SeedSequence(seed).spawn(count)


def _noise(world: World, random: np.random.Generator, n: int) -> Floats:
    """Independent numbers with mean 0 and variance 1."""
    if world.weather is Weather.HEAVY_TAILS:
        df = world.degrees_of_freedom
        return random.standard_t(df, n) * math.sqrt((df - 2) / df)
    return random.standard_normal(n)


def _scale(world: World, random: np.random.Generator, n: int) -> Floats:
    """The volatility of each bar, whose mean square is the variance of the world."""
    if world.weather is not Weather.REGIMES:
        return np.full(n, world.volatility)
    r = world.regimes
    stormy = _states(random.random(n), 1 / r.calm_bars, 1 / r.stormy_bars)
    share = r.stormy_bars / (r.calm_bars + r.stormy_bars)
    calm = world.volatility / math.sqrt(1 - share + share * r.ratio**2)
    return np.where(stormy > 0, calm * r.ratio, calm)


@kernel
def _states(chance: Floats, to_storm: float, to_calm: float) -> Floats:
    states = np.empty(len(chance))
    state = 0.0
    for t in range(len(chance)):
        if chance[t] < (to_storm if state == 0 else to_calm):
            state = 1.0 - state
        states[t] = state
    return states


@kernel
def _walk(
    noise: Floats,
    scale: Floats,
    coin: Floats,
    strength: float,
    sign: float,
    lookback: int,
    shock_weight: float,
    memory: float,
) -> tuple[Floats, Floats]:
    """Closes and signals. A lookback of 0 takes the signal from the coin.

    `scale[t]` belongs to the return that ends at the close of bar t. The signal of a bar is
    computed from its close and earlier ones only.
    """
    n = len(noise)
    close = np.empty(n)
    signal = np.empty(n)
    close[0] = 1.0
    signal[0] = coin[0]
    relative = 1.0  # The variance of GARCH divided by its mean.
    for t in range(1, n):
        shock = noise[t] * scale[t] * np.sqrt(relative)
        shock = min(max(shock, -MAX_SHOCK), MAX_SHOCK)
        if shock_weight > 0 or memory > 0:
            last = (shock / scale[t]) ** 2
            relative = 1 - shock_weight - memory + shock_weight * last + memory * relative
        close[t] = close[t - 1] * (1 + strength * signal[t - 1] + shock)
        if lookback == 0:
            signal[t] = coin[t]
        else:
            up = close[t] >= close[max(t - lookback, 0)]
            signal[t] = sign if up else -sign
    return close, signal


def _with_shape(close: Floats, world: World, random: np.random.Generator) -> Bars:
    """Add open, high, low and volume. They look plausible and carry no information."""
    n = len(close)
    open_ = np.concatenate([close[:1], close[:-1]])
    reach = np.minimum(np.abs(random.standard_normal((2, n))) * world.volatility / 2, MAX_SHOCK)
    return Bars(
        time=_times(n, world.bars_per_year),
        open=open_,
        high=np.maximum(open_, close) * (1 + reach[0]),
        low=np.minimum(open_, close) * (1 - reach[1]),
        close=close,
        volume=np.exp(random.standard_normal(n) * 0.5 + 10),
    )


def _times(n: int, bars_per_year: float) -> Times:
    """Workdays for about 252 bars per year, otherwise steps of equal length."""
    start = np.datetime64("2000-01-03")
    if 240 <= bars_per_year <= 262:
        days: Times = np.busday_offset(start, np.arange(n))
        return np.asarray(days, dtype="datetime64[us]")
    step = np.timedelta64(round(365.25 * 86_400 / bars_per_year), "s")
    times: Times = start.astype("datetime64[us]") + np.arange(n) * step
    return times
