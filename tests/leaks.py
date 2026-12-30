"""Strategies that look ahead, and strategies that only look as if they did."""

import math
from collections.abc import Callable

import numpy as np
from scipy import signal as filters

from fluke.compiled import Floats
from fluke.data.bars import Bars
from fluke.strategies import BandReversal, CoinFlips, Crossings
from fluke.strategies import Momentum as MomentumRule

type Rule = Callable[[Bars], Floats]


def moves(bars: Bars) -> Floats:
    """The return that ends at each bar. The first bar has none, and gets 0."""
    return np.append(0.0, bars.returns())


def trailing(values: Floats, window: int) -> Floats:
    """Mean of the last values up to each bar, of fewer at the start."""
    return np.array([values[max(0, t + 1 - window) : t + 1].mean() for t in range(len(values))])


# Leaks


def next_bar(bars: Bars) -> Floats:
    return np.append(np.sign(bars.returns()), 0.0)


def shifted_the_wrong_way(bars: Bars) -> Floats:
    """A sound rule, moved by one bar to make up for a shift that the engine does itself."""
    return np.roll(np.sign(bars.close - trailing(bars.close, 20)), -1)


def next_high(bars: Bars) -> Floats:
    return np.append(np.where(bars.high[1:] > bars.high[:-1], 1.0, 0.0), 0.0)


def centred_mean(bars: Bars) -> Floats:
    smooth = np.convolve(bars.close, np.ones(21) / 21, "same")
    return np.where(bars.close > smooth, -1.0, 1.0)


def scaled_over_everything(bars: Bars) -> Floats:
    return np.tanh((bars.close - bars.close.mean()) / bars.close.std())


def rank_in_everything(bars: Bars) -> Floats:
    return 1 - 2 * np.argsort(np.argsort(bars.close)) / (len(bars) - 1)


def filled_backwards(bars: Bars) -> Floats:
    """The warm-up gets the first signal that there is."""
    result = np.sign(bars.close - trailing(bars.close, 60))
    result[:60] = result[min(60, len(bars) - 1)]
    return result


def unconfirmed_turn(bars: Bars) -> Floats:
    """Long at the lowest and short at the highest of eleven closes, five of them to come."""
    result = np.zeros(len(bars))
    for t in range(5, len(bars) - 5):
        part = bars.close[t - 5 : t + 6]
        result[t] = float(bars.close[t] == part.min()) - float(bars.close[t] == part.max())
    return result


def week_known_on_monday(bars: Bars) -> Floats:
    """Blocks of five bars, whose last close is given to all of them."""
    ends = np.minimum(np.arange(len(bars)) // 5 * 5 + 4, len(bars) - 1)
    result: Floats = np.sign(bars.close[ends] - bars.close[np.maximum(ends - 5, 0)])
    return result


def stops_before_the_end(bars: Bars) -> Floats:
    """Knows no price of the future, but how long it lasts."""
    result = np.ones(len(bars))
    result[-20:] = 0.0
    return result


def avoids_crashes(bars: Bars) -> Floats:
    """Changes only before a loss of 8 %, which does not happen in the markets of the test."""
    result = np.ones(len(bars))
    result[:-1][bars.returns() < -0.08] = 0.0
    return result


def very_little(bars: Bars) -> Floats:
    result: Floats = 0.5 + 1e-6 * np.append(np.sign(bars.returns()), 0.0)
    return result


def honest_when_short(bars: Bars) -> Floats:
    """Behaves well with less than 1,000 bars, as in a quick test."""
    return next_bar(bars) if len(bars) >= 1000 else np.sign(moves(bars))


def two_sided_slope(bars: Bars) -> Floats:
    return np.sign(np.gradient(bars.close))


def smoothed_by_frequencies(bars: Bars) -> Floats:
    spectrum = np.fft.rfft(bars.close)
    spectrum[len(spectrum) // 20 + 1 :] = 0
    return np.sign(np.append(0.0, np.diff(np.fft.irfft(spectrum, len(bars)))))


def trend_removed(bars: Bars) -> Floats:
    t = np.arange(len(bars)) / len(bars)
    return np.where(bars.close > np.polyval(np.polyfit(t, bars.close, 1), t), -1.0, 1.0)


def only_the_first_bar(bars: Bars) -> Floats:
    """Knows the second bar at the first one, and does nothing else."""
    result = np.zeros(len(bars))
    result[0] = max(np.sign(bars.close[1] - bars.close[0]), 0.0)
    return result


def tiny_positions(bars: Bars) -> Floats:
    """A Sharpe ratio does not depend on the size of the positions."""
    return 5e-10 * next_bar(bars)


def one_bar_after_a_jump(bars: Bars) -> Floats:
    """Nothing but large moves count, and then the bar after them."""
    change = moves(bars)
    usual = np.sqrt(trailing(np.append(0.0, change[:-1] ** 2), 50))
    result = np.zeros(len(bars))
    jumps = np.flatnonzero(np.abs(change[60:-1]) > 2.8 * usual[60:-1]) + 60
    result[jumps] = np.sign(change[jumps + 1])
    return result


class FilledOnce:
    """A table that is made by the first call and used by all later ones."""

    def __init__(self) -> None:
        self.table: Floats | None = None

    def __call__(self, bars: Bars) -> Floats:
        if self.table is None:
            self.table = scaled_over_everything(bars)
        result = np.zeros(len(bars))
        known = min(len(bars), len(self.table))
        result[:known] = self.table[:known]
        return result


class RemembersTheLongest:
    """Keeps the signals of the longest series that it saw, and cuts them for a shorter one."""

    def __init__(self) -> None:
        self.best = np.zeros(0)

    def __call__(self, bars: Bars) -> Floats:
        if len(bars) > len(self.best):
            self.best = centred_mean(bars)
        return self.best[: len(bars)]


LEAKING: dict[str, Callable[[], Rule]] = {
    "next bar": lambda: next_bar,
    "shifted the wrong way": lambda: shifted_the_wrong_way,
    "next high": lambda: next_high,
    "centred mean": lambda: centred_mean,
    "scaled over everything": lambda: scaled_over_everything,
    "rank in everything": lambda: rank_in_everything,
    "filled backwards": lambda: filled_backwards,
    "unconfirmed turn": lambda: unconfirmed_turn,
    "week known on Monday": lambda: week_known_on_monday,
    "stops before the end": lambda: stops_before_the_end,
    "avoids crashes": lambda: avoids_crashes,
    "very little": lambda: very_little,
    "honest when short": lambda: honest_when_short,
    "two-sided slope": lambda: two_sided_slope,
    "smoothed by frequencies": lambda: smoothed_by_frequencies,
    "trend removed": lambda: trend_removed,
    "remembers the longest": RemembersTheLongest,
    "only the first bar": lambda: only_the_first_bar,
    "tiny positions": lambda: tiny_positions,
    "one bar after a jump": lambda: one_bar_after_a_jump,
    "filled once": FilledOnce,
}


# Clean


def crossing(bars: Bars) -> Floats:
    result: Floats = Crossings(((5, 40),)).signals(bars, 0, 1)[0]
    return result


def momentum(bars: Bars) -> Floats:
    return MomentumRule((20,)).signals(bars, 0, 1)[0] if len(bars) > 20 else np.zeros(len(bars))


def band(bars: Bars) -> Floats:
    result: Floats = BandReversal(((20, 1.5),)).signals(bars, 0, 1)[0]
    return result


def coin(bars: Bars) -> Floats:
    result: Floats = CoinFlips(1, 3, 7).signals(bars, 0, 1)[0]
    return result


def long_warm_up(bars: Bars) -> Floats:
    result = np.sign(bars.close - trailing(bars.close, 400))
    result[:400] = 0
    return result


def recursive_filter(bars: Bars) -> Floats:
    slow = filters.lfilter([0.02], [1, -0.98], moves(bars))
    return np.tanh(200 * np.asarray(slow, dtype=np.float64))


def rounds_differently(bars: Bars) -> Floats:
    """A one-sided filter by Fourier transform. Its rounding depends on the length."""
    kernel = 0.95 ** np.arange(200)
    result: Floats = np.tanh(3 * filters.fftconvolve(moves(bars), kernel)[: len(bars)])
    return result


def scaled_so_far(bars: Bars) -> Floats:
    count = np.arange(1, len(bars) + 1)
    mean = np.cumsum(bars.close) / count
    variance = np.maximum(np.cumsum(bars.close**2) / count - mean**2, 1e-6)
    return np.tanh((bars.close - mean) / np.sqrt(variance))


def rank_so_far(bars: Bars) -> Floats:
    ranks = [np.mean(bars.close[: t + 1] <= bars.close[t]) for t in range(len(bars))]
    result: Floats = 2 * np.array(ranks) - 1
    return result


def filled_forwards(bars: Bars) -> Floats:
    """Holds the side of the last large move."""
    result, side = np.zeros(len(bars)), 0.0
    for t, move in enumerate(moves(bars)):
        side = math.copysign(1, move) if abs(move) > 0.02 else side
        result[t] = side
    return result


def confirmed_turn(bars: Bars) -> Floats:
    """The same turns as above, but five bars later, when they are known."""
    return np.append(np.zeros(5), unconfirmed_turn(bars))[: len(bars)]


def last_full_week(bars: Bars) -> Floats:
    ends = (np.arange(len(bars)) + 1) // 5 * 5 - 1
    side = np.sign(bars.close[ends] - bars.close[np.maximum(ends - 5, 0)])
    return np.where(ends >= 5, side, 0.0)


def weekday(bars: Bars) -> Floats:
    days = bars.time.astype("datetime64[D]").astype(np.int64)
    return np.where(days % 7 == 4, 1.0, 0.0)


def heavy_volume(bars: Bars) -> Floats:
    usual = trailing(bars.volume, 50)
    return np.where(bars.volume > 1.5 * usual, np.sign(moves(bars)), 0.0)


def after_a_crash(bars: Bars) -> Floats:
    """Like the leak above, but it reacts when the loss is known."""
    return np.where(moves(bars) < -0.08, 1.0, 0.0)


def refitted(bars: Bars) -> Floats:
    """A regression on the last return, fitted anew every 100 bars on what was known then."""
    returns, result = moves(bars), np.zeros(len(bars))
    for start in range(100, len(bars), 100):
        past, following = returns[1 : start - 1], returns[2:start]
        slope = past @ following / (past @ past)
        result[start : start + 100] = np.tanh(100 * slope * returns[start : start + 100])
    return result


def tiny_and_rounded(bars: Bars) -> Floats:
    """Small positions whose last digits depend on the length of the series."""
    return 1e-8 * rounds_differently(bars)


def needs_both_sides(bars: Bars) -> Floats:
    """Fitted every 100 bars on the past, and fails if this has no rise or no fall."""
    change, result = moves(bars), np.zeros(len(bars))
    for start in range(30, len(bars), 100):
        past = np.sign(change[max(1, start - 60) : start])
        if len(np.unique(past)) < 2:
            raise ValueError("There is only one class")
        result[start : start + 100] = np.sign(past.mean())
    return result


def last_known_volume(bars: Bars) -> Floats:
    """Holes are filled with what was known before."""
    known = np.maximum.accumulate(np.where(np.isnan(bars.volume), 0, np.arange(len(bars))))
    volume = np.nan_to_num(bars.volume[known])
    return np.append(0.0, np.sign(np.diff(volume)))


class RemembersByContent:
    """Keeps its answers, but for exactly the same bars only."""

    def __init__(self) -> None:
        self.known: dict[str, Floats] = {}

    def __call__(self, bars: Bars) -> Floats:
        return self.known.setdefault(bars.fingerprint(), np.sign(moves(bars)))


CLEAN: dict[str, Callable[[], Rule]] = {
    "crossing": lambda: crossing,
    "momentum": lambda: momentum,
    "band": lambda: band,
    "coin": lambda: coin,
    "long warm-up": lambda: long_warm_up,
    "recursive filter": lambda: recursive_filter,
    "rounds differently": lambda: rounds_differently,
    "scaled so far": lambda: scaled_so_far,
    "rank so far": lambda: rank_so_far,
    "filled forwards": lambda: filled_forwards,
    "confirmed turn": lambda: confirmed_turn,
    "last full week": lambda: last_full_week,
    "weekday": lambda: weekday,
    "heavy volume": lambda: heavy_volume,
    "after a crash": lambda: after_a_crash,
    "refitted": lambda: refitted,
    "remembers by content": RemembersByContent,
    "tiny and rounded": lambda: tiny_and_rounded,
    "needs both sides": lambda: needs_both_sides,
    "last known volume": lambda: last_known_volume,
}
