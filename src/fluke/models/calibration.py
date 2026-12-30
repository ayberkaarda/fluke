"""How far a forecast can be trusted, learned from its own past errors only."""

from statistics import NormalDist
from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints, kernel

LEVELS: Final = (0.5, 0.8, 0.9, 0.95)
"""How much each range is meant to hold."""
KNOWN: Final = 100
"""Errors that must be known before there is a range or a chance."""
MEMORY: Final = 500
"""The last errors that a range is made of."""
TIE: Final = 1e-9
"""Rounding must not decide which error is the right one."""
RATE: Final = 0.01
"""How fast a range answers to misses."""
NEIGHBOURS: Final = 400
"""Earlier forecasts like the present one, whose outcomes tell the chance of a rise."""


def adaptive_reach(errors: Floats, level: float, horizon: int, *, rate: float = RATE) -> Floats:
    """How large an error has to be allowed at each bar, so that `level` of them are held.

    `errors[t]` is known at the close of bar t + horizon, and NaN where there was no forecast. A
    rate of 0 turns the adaptation off.
    """
    if not 0 < level < 1 or horizon < 1:
        raise ValueError("A range needs a level between 0 and 1 and a horizon of at least 1 bar")
    return _adaptive_reach(errors, level, horizon, rate, KNOWN, MEMORY)


@kernel
def _adaptive_reach(
    errors: Floats, level: float, horizon: int, rate: float, known: int, memory: int
) -> Floats:
    """Conformal quantiles with the adaptation of Gibbs and Candes (2021)."""
    n = len(errors)
    reach = np.full(n, np.nan)
    last = np.empty(memory)
    count = 0
    miss = 1 - level  # The share of misses that is asked for now.
    for t in range(horizon, n):
        new = t - horizon  # The outcome of this forecast has just become known.
        if not np.isnan(errors[new]):
            if not np.isnan(reach[new]):
                missed = 1.0 if errors[new] > reach[new] else 0.0
                miss += rate * (1 - level - missed)
            last[count % memory] = errors[new]
            count += 1
        if count < known or np.isnan(errors[new]):
            continue
        have = np.sort(last[: min(count, memory)])
        # The +1 is the present forecast itself, which is one more of the same kind.
        place = int(np.ceil((len(have) + 1) * (1 - miss) - TIE))
        reach[t] = have[min(max(place, 1), len(have)) - 1]
    return reach


def ranges(errors: Floats, horizon: int, *, rate: float = RATE) -> Floats:
    """The reach for each of the levels, one row each. A higher level never has a smaller range."""
    rows = [adaptive_reach(errors, level, horizon, rate=rate) for level in LEVELS]
    result: Floats = np.maximum.accumulate(np.stack(rows), axis=0)
    return result


def normal_reach(level: float) -> float:
    """The reach in standard deviations if errors had a normal distribution."""
    return NormalDist().inv_cdf((1 + level) / 2)


def chance_of_a_rise(
    scores: Floats, rose: Floats, level: float, *, neighbours: int = NEIGHBOURS
) -> tuple[Floats, Floats, Floats]:
    """The share of rises after earlier forecasts like the present one, and the ends of its range.

    `scores[t]` is what a model says at bar t and `rose[t]` whether the next move went up: 1, 0, or
    NaN for no move. The outcome of bar t - 1 is the last one that is known at bar t. The range is
    the one of Wilson (1927). Of forecasts that are equally close, the later ones count.
    """
    if not 0 <= level < 1 or neighbours < 1:
        raise ValueError("A chance needs a level from 0 to 1 and at least 1 neighbour")
    share, count = _share_nearby(scores, rose, neighbours, KNOWN)
    z = normal_reach(level) if level else 0.0
    with np.errstate(invalid="ignore", divide="ignore"):
        middle = (share + z**2 / (2 * count)) / (1 + z**2 / count)
        side = z / (1 + z**2 / count) * np.sqrt(share * (1 - share) / count + z**2 / (4 * count**2))
    return share, middle - side, middle + side


@kernel
def _share_nearby(scores: Floats, rose: Floats, neighbours: int, known: int) -> tuple[Floats, Ints]:
    n = len(scores)
    share = np.full(n, np.nan)
    count = np.zeros(n, dtype=np.int64)
    # The earlier forecasts, in rising order of their scores. Equal ones stand in order of time.
    sorted_scores = np.empty(n)
    outcomes = np.empty(n)
    times = np.empty(n, dtype=np.int64)
    have = 0
    for t in range(1, n):
        if not (np.isnan(scores[t - 1]) or np.isnan(rose[t - 1])):
            place = have
            while place > 0 and sorted_scores[place - 1] > scores[t - 1]:
                sorted_scores[place] = sorted_scores[place - 1]
                outcomes[place] = outcomes[place - 1]
                times[place] = times[place - 1]
                place -= 1
            sorted_scores[place], outcomes[place], times[place] = scores[t - 1], rose[t - 1], t - 1
            have += 1
        if have < known or np.isnan(scores[t]):
            continue
        wanted = min(neighbours, have)
        distance = np.abs(sorted_scores[:have] - scores[t])
        limit = np.partition(distance, wanted - 1)[wanted - 1]
        rises, taken, last = 0.0, 0, 0
        for i in range(have):
            if distance[i] < limit:
                rises += outcomes[i]
                taken += 1
            elif distance[i] == limit:
                last += 1
        # Fill up with the latest of those at the limit.
        edge = np.empty(last, dtype=np.int64)
        j = 0
        for i in range(have):
            if distance[i] == limit:
                edge[j] = i
                j += 1
        order = np.argsort(-times[edge])
        for i in edge[order[: wanted - taken]]:
            rises += outcomes[i]
        share[t] = rises / wanted
        count[t] = wanted
    return share, count
