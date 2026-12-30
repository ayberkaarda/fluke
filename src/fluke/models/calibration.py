"""How far a forecast can be trusted, learned from its own past errors only."""

from statistics import NormalDist
from typing import Final

import numpy as np

from fluke.compiled import Floats, Ints, kernel

LEVELS: Final = (0.5, 0.8, 0.9, 0.95)
"""How much each range is meant to hold."""
KNOWN: Final = 100
"""Errors that must be known before there is a range or a chance."""
TIE: Final = 1e-9
"""Rounding must not decide which error is the right one."""
RATE: Final = 0.02
"""How far one miss moves a reach, in the unit of the errors."""
NEIGHBOURS: Final = 400
"""Earlier forecasts like the present one, whose outcomes tell the chance of a rise."""


def ranges(errors: Floats, horizon: int, *, rate: float = RATE) -> Floats:
    """How large an error is allowed at each bar, one row for each of the levels.

    `errors[t]` is known at the close of bar t + horizon, and NaN where there was no forecast. Each
    reach begins with a quantile of the first known errors. After each outcome it grows by `rate`
    times the promised level if the error was larger, and shrinks by `rate` times the rest if not.
    A higher level never has a smaller reach. A reach below 0 is a range that holds nothing.
    """
    if horizon < 1 or rate < 0:
        raise ValueError("A range needs a horizon of at least 1 bar and a rate of at least 0")
    return _ranges(errors, np.array(LEVELS), horizon, rate, KNOWN)


@kernel
def _ranges(errors: Floats, levels: Floats, horizon: int, rate: float, known: int) -> Floats:
    """Quantile tracking of Angelopoulos, Candes and Tibshirani (2023), with delayed outcomes."""
    n, count = len(errors), 0
    reach = np.full((len(levels), n), np.nan)
    first = np.empty(known)
    wanted = np.zeros(len(levels))
    for t in range(horizon, n):
        new = t - horizon  # The outcome of this forecast has just become known.
        if np.isnan(errors[new]):
            continue
        if count < known:
            first[count] = errors[new]
            count += 1
            if count == known:
                first.sort()
                for i in range(len(levels)):
                    # The +1 is the next error itself, which is one more of the same kind.
                    place = int(np.ceil((known + 1) * levels[i] - TIE))
                    wanted[i] = first[min(place, known) - 1]
        for i in range(len(levels)):
            # What counts is the range that was given, and not the one that was wanted.
            if not np.isnan(reach[i, new]):
                missed = 1.0 if errors[new] > reach[i, new] else 0.0
                wanted[i] += rate * (missed - (1 - levels[i]))
        if count == known:
            reach[0, t] = wanted[0]
            for i in range(1, len(levels)):
                reach[i, t] = max(wanted[i], reach[i - 1, t])
    return reach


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
