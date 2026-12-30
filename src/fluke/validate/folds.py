"""Splits of a time series into bars to learn from and bars to test on.

The label of bar t is made of the returns of the bars t + 1 to t + horizon. So the labels of
neighbouring bars share returns, and a bar next to a test block knows a part of its answers. Purging
leaves such bars out. The embargo leaves out some more, for what lasts longer than a label.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from fluke.compiled import Ints


@dataclass(frozen=True, eq=False)
class Split:
    """Numbers of bars, in rising order."""

    train: Ints
    test: Ints


def purged_folds(
    bars: int, folds: int, *, horizon: int, look_back: int, embargo: int
) -> list[Split]:
    """Cut the bars into blocks, and test on each one what was learned from the others.

    A bar is not learned from if its label or one of its inputs contains a return of the label of a
    tested bar. `look_back` is the number of returns that the inputs of a bar are made of. After the
    last such bar `embargo` more are left out. Inputs that remember everything need `forward_folds`.
    """
    _check(bars, horizon, embargo)
    if look_back < 0:
        raise ValueError("Inputs cannot look back less than 0 bars")
    if not 2 <= folds <= bars:
        raise ValueError(f"There can be 2 to {bars} folds, not {folds}")
    every = np.arange(bars)
    borders = np.arange(folds + 1) * bars // folds
    splits = []
    for first, end in pairwise(borders.tolist()):
        # The labels of the block use the returns from first + 1 to end - 1 + horizon.
        before = every + horizon <= first
        after = every >= end - 1 + horizon + look_back + embargo
        splits.append(Split(every[before | after], every[first:end]))
    return splits


def forward_folds(bars: int, folds: int, *, horizon: int, embargo: int) -> list[Split]:
    """Test on blocks of the second half, each with what was known before it.

    Nothing that was learned from can contain a tested return, however far the inputs look back.
    """
    _check(bars, horizon, embargo)
    first = bars // 2
    if not 1 <= folds <= bars - first or first - horizon - embargo < 0:
        raise ValueError(f"{bars} bars are too few for {folds} folds that only look forward")
    borders = first + np.arange(folds + 1) * (bars - first) // folds
    return [
        Split(np.arange(start - horizon - embargo + 1), np.arange(start, end))
        for start, end in pairwise(borders.tolist())
    ]


def shuffled_folds(bars: int, folds: int, seed: int) -> list[Split]:
    """The usual folds in a random order. They are wrong here, and are kept to show how wrong."""
    if not 2 <= folds <= bars:
        raise ValueError(f"There can be 2 to {bars} folds, not {folds}")
    order = np.random.default_rng(seed).permutation(bars)
    parts = [np.sort(part) for part in np.array_split(order, folds)]
    return [Split(np.setdiff1d(np.arange(bars), part), part) for part in parts]


def walk_forward(
    bars: int, *, start: int, step: int, horizon: int, embargo: int
) -> Iterator[Split]:
    """Learn from the past, test on the next `step` bars, and go on from there until the end.

    At the close of the first tested bar the labels of the last `horizon` bars are not known yet.
    They are left out, and `embargo` more.
    """
    _check(bars, horizon, embargo)
    if step < 1 or start - horizon - embargo < 0:
        raise ValueError("A walk needs a step of at least 1 bar and something to learn from")
    for first in range(start, bars, step):
        yield Split(
            np.arange(first - horizon - embargo + 1), np.arange(first, min(first + step, bars))
        )


def _check(bars: int, horizon: int, embargo: int) -> None:
    if bars < 1 or horizon < 1 or embargo < 0:
        raise ValueError("Splits need bars, a horizon of at least 1 and an embargo of at least 0")
