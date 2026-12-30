"""Finds what is odd in usable prices. Nothing is changed or filled."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Final

import numpy as np

from fluke.data.bars import Bars, Finding, FindingKind

JUMP: Final = 20.0
"""A move is a jump if it is more than this many times the median move of the series."""
LONG_WEEKEND: Final = np.timedelta64(4, "D")
"""From Friday to Tuesday. A longer break in daily prices of workdays is listed."""


class Calendar(StrEnum):
    """When bars are expected."""

    CONTINUOUS = "continuous"
    WORKDAYS = "workdays"


def moment(time: np.datetime64) -> datetime:
    """A time of a bar as a Python object."""
    since = int(time.astype("datetime64[us]").astype(np.int64))
    # `fromtimestamp` fails on Windows for times before 1970.
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(microseconds=since)


def usual_step(bars: Bars) -> np.timedelta64:
    """The most common distance between two bars, and the shortest of them if there are several."""
    steps, counts = np.unique(np.diff(bars.time), return_counts=True)
    step: np.timedelta64 = steps[np.argmax(counts)]
    return step


def guess_calendar(bars: Bars) -> Calendar:
    """Daily bars without any Saturday or Sunday follow workdays."""
    days = bars.time.astype("datetime64[D]")
    daily = usual_step(bars) == np.timedelta64(1, "D")
    return Calendar.WORKDAYS if daily and np.is_busday(days).all() else Calendar.CONTINUOUS


def inspect(bars: Bars, calendar: Calendar) -> list[Finding]:
    """List missing bars and price jumps."""
    step = usual_step(bars)
    distance = np.diff(bars.time)
    workdays = calendar is Calendar.WORKDAYS
    limit = LONG_WEEKEND if workdays else step
    found = [
        Finding(
            kind=FindingKind.MISSING_BARS,
            time=moment(bars.time[i]),
            detail=f"the next bar is {distance[i] / step:g} steps later",
        )
        for i in np.flatnonzero(distance > limit)
    ]
    if workdays:
        days = bars.time.astype("datetime64[D]")
        missing = np.busday_count(days[:-1], days[1:]) - 1
        found += [
            Finding(
                kind=FindingKind.MISSING_DAYS,
                time=moment(bars.time[i]),
                detail=f"{missing[i]} weekdays without a bar follow; they may be holidays",
            )
            for i in np.flatnonzero((missing > 0) & (distance <= limit))
        ]
    moves = np.abs(np.diff(np.log(bars.close)))
    moving = moves[moves > 0]
    if len(moving) > 0:
        times = moves / np.median(moving)
        found += [
            Finding(
                kind=FindingKind.PRICE_JUMP,
                time=moment(bars.time[i + 1]),
                detail=f"the move is {times[i]:.0f} times the usual one",
            )
            for i in np.flatnonzero(times > JUMP)
        ]
    return sorted(found, key=lambda finding: finding.time)
