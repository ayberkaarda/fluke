"""Finds signals that use bars which were not known yet.

A signal at bar t may use the bars up to t. So it must stay the same if the later bars are taken
away or replaced. The detector does both at many places and compares.

It can prove that a strategy leaks, but never that it does not.
"""

import io
from contextlib import redirect_stdout
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import Bars
from fluke.data.futures import Future, with_future
from fluke.engine.run import (
    BLOCK_BYTES,
    Strategy,
    StrategyError,
    checked_signals,
    checksums,
)
from fluke.honesty.identity import strategy_key

TOLERANCE: Final = 1e-9
"""Smaller changes are taken as rounding. Filters round differently for another length."""


class Method(StrEnum):
    """How a leak was found."""

    TAKEN_AWAY = "future taken away"
    REPLACED = "future replaced"


class Outcome(StrEnum):
    """What the detector says about a strategy."""

    LEAK = "leak"
    UNREPEATABLE = "unrepeatable"
    """The same bars gave different signals, so a difference means nothing."""
    NOTHING_FOUND = "nothing-found"


@dataclass(frozen=True)
class Leak:
    """A signal that changed although all its bars stayed the same."""

    method: Method
    variant: int
    bar: int
    """The bar of the signal."""
    known: int
    """The bars before this one were left as they are. The signal needs this bar or a later one."""
    size: float


@dataclass(frozen=True)
class LeakReport:
    """What was tested and what was found."""

    outcome: Outcome
    strategy: str
    strategy_key: str
    """Checksum of the code and the settings."""
    market_key: str
    """Checksum of the prices."""
    trial_keys: tuple[bytes, ...]
    """Checksum of the signals of each variant. With the two above, the report belongs to exactly
    one strategy with its settings in one market."""
    variants: int
    bars: int
    runs: int
    skipped: int
    """How many of these runs failed because the strategy could not work with so few bars. There
    the future was only replaced and not taken away."""
    first: Leak | None
    """The leak at the earliest bar."""
    largest: Leak | None
    found_by: tuple[Method, ...]
    changes: int
    """How often a signal changes from one bar to the next, all variants together. A strategy that
    never does anything shows no leak either."""


def look_for_leaks(strategy: Strategy, bars: Bars, *, cuts: int = 50, seed: int = 0) -> LeakReport:
    """Take away and replace the future at several places. What the strategy prints is dropped."""
    if strategy.variants < 1:
        raise StrategyError(f"The strategy {strategy.name} has no variants")
    if len(bars) < 3 or cuts < 1:
        raise ValueError("The detector needs at least 3 bars and 1 cut")
    places = _places(bars, cuts)
    size = max(1, BLOCK_BYTES // (8 * len(bars) * len(places)))
    leaks: list[Leak] = []
    runs = skipped = changes = 0
    repeatable = True
    identity, keys = strategy_key(strategy), list[bytes]()
    with redirect_stdout(io.StringIO()):
        for first in range(0, strategy.variants, size):
            last = min(first + size, strategy.variants)
            # Short series first. A strategy that remembers the longest one it saw would otherwise
            # answer all later questions from its memory.
            short = {}
            for known in places:
                try:
                    short[known] = _run(strategy, bars[:known], first, last)
                except StrategyError:
                    skipped += 1
            full = _run(strategy, bars, first, last)
            keys += checksums(full)
            if not short:
                raise StrategyError(
                    f"The strategy {strategy.name} works with all {len(bars)} bars only, so the "
                    "future cannot be taken away. Where there are too few bars it should return 0"
                )
            for known, signals in short.items():
                leaks += _compare(Method.TAKEN_AWAY, signals, full, known, first)
            for known in places:
                for future in Future:
                    signals = _run(strategy, with_future(bars, known, future, seed), first, last)
                    leaks += _compare(Method.REPLACED, signals, full, known, first)
            repeatable &= bool(
                (np.abs(_run(strategy, bars, first, last) - full) <= TOLERANCE).all()
            )
            runs += len(places) * (1 + len(Future)) + 2
            changes += int(np.count_nonzero(np.diff(full)))
    if not repeatable:
        leaks = []
    outcome = Outcome.LEAK if leaks else Outcome.NOTHING_FOUND
    return LeakReport(
        outcome=outcome if repeatable else Outcome.UNREPEATABLE,
        strategy=strategy.name,
        strategy_key=identity,
        market_key=bars.fingerprint(),
        trial_keys=tuple(keys),
        variants=strategy.variants,
        bars=len(bars),
        runs=runs,
        skipped=skipped,
        first=min(leaks, key=lambda leak: leak.bar, default=None),
        largest=max(leaks, key=lambda leak: leak.size, default=None),
        found_by=tuple(method for method in Method if any(leak.method is method for leak in leaks)),
        changes=changes,
    )


def _places(bars: Bars, cuts: int) -> list[int]:
    """Where to cut, as the number of bars that stay known, in rising order.

    Half of the places are spread evenly. The others lie directly before the largest moves and
    volumes, because rules that wait for something rare look ahead there.
    """
    n = len(bars)
    even = np.linspace(2, n - 1, max(1, cuts - cuts // 2)).astype(np.int64)
    returns, volume = bars.returns(), np.nan_to_num(bars.volume[1:], nan=-1.0)
    orders = (np.argsort(returns), np.argsort(-returns), np.argsort(-volume))
    places = set(even.tolist())
    # Take turns between the largest falls, rises and volumes until there are enough.
    for index in np.column_stack(orders).ravel().tolist():
        if len(places) >= min(cuts, n - 2):
            break
        if index >= 1:  # The move of return i happens in bar i + 1, and 2 bars must stay.
            places.add(index + 1)
    return sorted(places)


def _run(strategy: Strategy, bars: Bars, first: int, last: int) -> Floats:
    try:
        return checked_signals(strategy, bars, first, last).copy()
    except Exception as error:
        raise StrategyError(
            f"The strategy {strategy.name} failed with {len(bars)} bars: "
            f"{type(error).__name__}: {error}"
        ) from error


def _compare(method: Method, signals: Floats, full: Floats, known: int, first: int) -> list[Leak]:
    """The earliest and the largest change in the signals of the known bars."""
    change = np.abs(signals[:, :known] - full[:, :known])
    leaking = change > TOLERANCE
    if not leaking.any():
        return []
    earliest = int(np.argmax(leaking.any(axis=0)))
    largest = np.unravel_index(int(np.argmax(change)), change.shape)
    found = [(int(np.argmax(change[:, earliest])), earliest), (int(largest[0]), int(largest[1]))]
    return [Leak(method, first + row, bar, known, float(change[row, bar])) for row, bar in found]
