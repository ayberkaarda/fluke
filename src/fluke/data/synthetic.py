"""Synthetic markets whose true answer is known.

The return of a bar is `strength * signal + volatility * noise`. The noise has mean zero whatever
happened before, so without a planted signal no rule can expect to earn anything. Whoever follows
a planted signal expects the stated Sharpe ratio.
"""

import hashlib
import math
from enum import StrEnum
from functools import cache
from typing import Final

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from scipy import integrate, stats

from fluke.compiled import Floats, kernel
from fluke.data.bars import MAX_PRICE, MIN_PRICE, Bars, Market, Origin, Times, Truth

WARM_UP: Final = 500
"""Bars that are made and thrown away, so that every world starts in its usual state."""
MAX_NOISE: Final = 15.0
"""Noise is cut here on both sides, before it is scaled to the variance 1."""
MAX_SHOCK: Final = 0.75
"""Shocks are cut at this size, so that prices stay positive. The limits below make it so rare that
the stated volatility and Sharpe ratio hold within 1 %."""
MAX_SCALE: Final = 0.1
"""The largest volatility of a bar in a storm."""
MAX_CLUSTERED: Final = 0.02
"""The largest volatility with clusters, whose storms have no upper limit."""
FIRST_PRICE: Final = 100.0
MAX_YEARS: Final = 5_000
HOURS: Final = 7
"""Bars on each day of the hourly market."""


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
    """A coin that is thrown again for every bar. Past prices say nothing about it."""
    PERIODS = "periods"
    """A coin that counts for some bars. The first returns of a period show it weakly."""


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
    bars_per_year: float = Field(default=252.0, ge=1, le=1_000_000)
    signal: PlantedSignal | None = None
    garch: Garch = Garch()
    regimes: Regimes = Regimes()
    degrees_of_freedom: float = Field(default=4.0, gt=2, le=100)
    """Of Student's t distribution."""


def market(world: World) -> Market:
    """Make the market of a world. The same world always gives the same market."""
    _check(world)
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
        if planted.kind in (SignalKind.HIDDEN, SignalKind.PERIODS):
            throws = coins.integers(0, 2, n // lookback + 1) * 2.0 - 1.0
            coin, lookback = np.repeat(throws, lookback)[:n], 0
        elif planted.kind is SignalKind.REVERSAL:
            sign = -1.0
    garch = world.garch if world.weather is Weather.CLUSTERS else Garch(shock=0, memory=0)
    close, signal = _walk(shocks, scale, coin, strength, sign, lookback, garch.shock, garch.memory)
    close, signal = close[WARM_UP:], signal[WARM_UP:]
    close = close / close[0] * FIRST_PRICE
    if not (close.min() > 2 * MIN_PRICE and close.max() < MAX_PRICE / 2):
        raise ValueError("The prices leave the allowed range. Use fewer bars or calmer ones")

    truth = Truth(
        description=world.model_dump_json(),
        sharpe=0.0 if planted is None else planted.sharpe,
        signal=None if planted is None else signal,
    )
    # The name tells worlds apart that differ in any setting.
    settings = hashlib.sha256(truth.description.encode()).hexdigest()[:8]
    return Market(
        name=f"synthetic-{world.weather}-{world.seed}-{settings}",
        bars=_with_shape(close, world, shapes),
        bars_per_year=world.bars_per_year,
        origin=Origin(source="synthetic", synthetic=True),
        truth=truth,
    )


def hourly_with_holes(bars: int, seed: int, *, holes: bool = True) -> Market:
    """Seven bars on each workday, some hours missing, and without volume here and there.

    It is for the search for leaks. A rule that joins days to their hours or fills holes with later
    values does nothing wrong in a market that has neither.
    """
    random = np.random.default_rng([seed, 7])
    count = bars + bars // 25 + 7
    world = World(
        weather=Weather.REGIMES, bars=count, seed=seed, volatility=0.004, bars_per_year=1764
    )
    made = market(world)
    kept = np.sort(random.choice(count, bars, replace=False))
    days = np.busday_offset(np.datetime64("2000-01-03"), np.arange(count) // HOURS)
    time = days.astype("datetime64[us]") + (14 + np.arange(count) % HOURS) * np.timedelta64(1, "h")
    volume = made.bars.volume[kept]
    if holes:
        volume[random.random(bars) < 0.04] = np.nan
    old = made.bars
    shape = Bars(time[kept], old.open[kept], old.high[kept], old.low[kept], old.close[kept], volume)
    return Market(
        name=f"synthetic-hourly-{seed}" + ("" if holes else "-without-holes"),
        bars=shape,
        bars_per_year=world.bars_per_year,
        origin=made.origin,
    )


def _check(world: World) -> None:
    """Refuse settings for which the stated volatility and Sharpe ratio would not hold."""
    signal = world.signal
    if signal is not None and signal.kind is SignalKind.HIDDEN and signal.bars != 1:
        raise ValueError("A hidden signal is thrown for every bar, so its bars must be 1")
    if world.weather is Weather.CLUSTERS:
        shock, memory = world.garch.shock, world.garch.memory
        if 3 * shock**2 + 2 * shock * memory + memory**2 >= 1:
            raise ValueError(
                "GARCH needs 3 shock^2 + 2 shock memory + memory^2 of less than 1, otherwise its "
                "storms are too wild to state a volatility"
            )
        if world.volatility > MAX_CLUSTERED:
            raise ValueError(f"With clusters the volatility is at most {MAX_CLUSTERED}")
    if world.weather is Weather.REGIMES and max(_regime_scales(world)) > MAX_SCALE:
        raise ValueError(f"The volatility in a storm is at most {MAX_SCALE}")


def _spawn(seed: int, count: int) -> list[np.random.SeedSequence]:
    return np.random.SeedSequence(seed).spawn(count)


def _noise(world: World, random: np.random.Generator, n: int) -> Floats:
    """Independent numbers with mean 0 and variance 1."""
    if world.weather is not Weather.HEAVY_TAILS:
        return random.standard_normal(n).clip(-MAX_NOISE, MAX_NOISE)
    df = world.degrees_of_freedom
    cut: Floats = random.standard_t(df, n).clip(-MAX_NOISE, MAX_NOISE)
    return cut / math.sqrt(_cut_variance(df))


@cache
def _cut_variance(df: float) -> float:
    """The variance of Student's t distribution after the cut at both sides.

    Near 2 degrees of freedom the formula df / (df - 2) of the uncut one is wrong by any factor.
    """
    density = stats.t(df).pdf
    inside = integrate.quad(lambda x: x * x * density(x), 0, MAX_NOISE, epsabs=1e-12)[0]
    return float(2 * (inside + MAX_NOISE**2 * stats.t(df).sf(MAX_NOISE)))


def _scale(world: World, random: np.random.Generator, n: int) -> Floats:
    """The volatility of each bar, whose mean square is the variance of the world."""
    if world.weather is not Weather.REGIMES:
        return np.full(n, world.volatility)
    r = world.regimes
    share = r.stormy_bars / (r.calm_bars + r.stormy_bars)
    # The first state comes from the long-run shares, so every bar has the stated variance.
    first = 1.0 if random.random() < share else 0.0
    stormy = _states(random.random(n), first, 1 / r.calm_bars, 1 / r.stormy_bars)
    calm, storm = _regime_scales(world)
    return np.where(stormy > 0, storm, calm)


def _regime_scales(world: World) -> tuple[float, float]:
    """The volatility in calm and in stormy periods."""
    r = world.regimes
    share = r.stormy_bars / (r.calm_bars + r.stormy_bars)
    calm = world.volatility / math.sqrt(1 - share + share * r.ratio**2)
    return calm, calm * r.ratio


@kernel
def _states(chance: Floats, state: float, to_storm: float, to_calm: float) -> Floats:
    states = np.empty(len(chance))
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
    reach = np.minimum(np.abs(random.standard_normal((2, n))) * world.volatility / 2, 0.5)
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
