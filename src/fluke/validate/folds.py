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


def purged_folds(bars: int, folds: int, *, horizon: int, embargo: int) -> list[Split]:
    """Cut the bars into blocks, and test on each one what was learned from the others.

    A bar is not learned from if its label shares a return with the label of a tested bar, or if it
    is one of the `embargo` bars that follow after the last shared return.
    """
    _check(bars, horizon, embargo)
    if not 2 <= folds <= bars:
        raise ValueError(f"There can be 2 to {bars} folds, not {folds}")
    every = np.arange(bars)
    borders = np.arange(folds + 1) * bars // folds
    splits = []
    for first, end in pairwise(borders.tolist()):
        # The labels of the block use the returns from first + 1 to end - 1 + horizon.
        before = every + horizon <= first
        after = every >= end - 1 + horizon + embargo
        splits.append(Split(every[before | after], every[first:end]))
    return splits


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
