"""Finds signals that use bars which were not known yet.

A signal at bar t may use the bars up to t. So it must stay the same if the later bars are taken
away or replaced. The detector does both at many places and compares.

It can show that signals depend on later bars, but never that they do not.
"""

import copy
import io
from collections.abc import Callable
from contextlib import redirect_stdout
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Final

import numpy as np

from fluke.compiled import Flags, Floats, Ints
from fluke.data.bars import Bars
from fluke.data.futures import Future, with_future
from fluke.engine.run import (
    ROUNDING,
    Strategy,
    StrategyError,
    blocks,
    checked_signals,
    checksums,
    variants_of,
)
from fluke.honesty.identity import strategy_key

CUTS: Final = 100
TOLERANCE: Final = 1e-9
"""Smaller changes are taken as rounding, as a part of the largest position of the variant. Filters
round differently for another length."""
REPEATS: Final = 10
"""How often a suspected variant runs again, to see whether it only throws dice."""
ENOUGH: Final = 0.5
"""The part of the runs of each method that must work before nothing found means anything."""


class Method(StrEnum):
    """How a leak was found."""

    TAKEN_AWAY = "future taken away"
    REPLACED = "future replaced"


class Outcome(StrEnum):
    """What the detector says about a strategy."""

    LEAK = "leak"
    """At least one variant that repeats itself depends on later bars."""
    UNREPEATABLE = "unrepeatable"
    """The same bars gave different signals, so a difference means nothing."""
    UNCHECKABLE = "uncheckable"
    """The strategy failed too often with fewer bars or another future."""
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
    failed: int
    """How many of these runs ended with an error of the strategy, and so show nothing."""
    invalid: int
    """How many of them gave something that is no signal, and so show nothing either."""
    problem: str | None
    """The first of these errors, with the bars that the strategy got."""
    unrepeatable: int
    """Variants that gave other signals for the same bars. Nothing is known about them."""
    first: Leak | None
    """The leak at the earliest bar."""
    largest: Leak | None
    found_by: tuple[Method, ...]
    changes: int
    """How often a signal changes from one bar to the next, all variants together. A strategy that
    never does anything shows no leak either."""


class _InvalidError(StrategyError):
    """The strategy worked, but what it returned is no signal."""


@dataclass
class _Runs:
    """Runs a strategy, always as if it had just been loaded, and keeps count of what fails."""

    fresh: Callable[[], Strategy]
    variants: int
    bars: Bars
    count: int = 0
    failed: int = 0
    invalid: int = 0
    problem: str | None = None
    done: dict[Method, int] = field(default_factory=lambda: dict.fromkeys(Method, 0))
    tried: dict[Method, int] = field(default_factory=lambda: dict.fromkeys(Method, 0))

    def whole(self, first: int, last: int, *, times: int = 1) -> list[Floats]:
        """The signals of the whole series, asked for several times from the same object."""
        strategy = self.fresh()
        if variants_of(strategy) != self.variants:
            raise StrategyError("The number of variants is another one each time")
        self.count += times
        where = f"all {len(self.bars)} bars"
        return [_run(strategy, self.bars, first, last, where) for _ in range(times)]

    def probe(self, method: Method, bars: Bars, first: int, last: int, where: str) -> Floats | None:
        """The signals of other bars, or None if the strategy cannot work with them."""
        self.count += 1
        self.tried[method] += 1
        try:
            signals = _run(self.fresh(), bars, first, last, where)
        except StrategyError as error:
            if isinstance(error, _InvalidError):
                self.invalid += 1
            else:
                self.failed += 1
            self.problem = self.problem or str(error)
            return None
        self.done[method] += 1
        return signals

    def enough(self) -> bool:
        """Whether both methods could compare at a good part of the places."""
        return all(self.done[method] >= ENOUGH * self.tried[method] for method in Method)


@dataclass(frozen=True)
class _Changes:
    """The changes of one comparison: the earliest one of each variant, and the largest one."""

    method: Method
    known: int
    bars: Ints
    sizes: Floats


def look_for_leaks(
    strategy: Strategy,
    bars: Bars,
    *,
    cuts: int = CUTS,
    seed: int = 0,
    fresh: Callable[[], Strategy] | None = None,
) -> LeakReport:
    """Take away and replace the future at several places. What the strategy prints is dropped.

    A backtest asks a strategy that has seen nothing before. So every run here gets a new one from
    `fresh`, for example `lambda: load_strategy(file)`. Without it the strategy is copied, which
    does not reset what its module remembers.
    """
    count = variants_of(strategy)
    if len(bars) < 3 or cuts < 1:
        raise ValueError("The detector needs at least 3 bars and 1 cut")
    runs = _Runs(fresh or copies(strategy), count, bars)
    places = _places(bars, cuts, seed)
    leaks: list[Leak] = []
    changes = unrepeatable = 0
    identity, keys = strategy_key(strategy), list[bytes]()
    with redirect_stdout(io.StringIO()):
        for first, last in blocks(count, len(bars)):
            found, steady, moves, new = _look(runs, first, last, places, seed)
            leaks += found
            unrepeatable += int(np.count_nonzero(~steady))
            changes += moves
            keys += new
    if leaks:
        outcome = Outcome.LEAK
    elif unrepeatable:
        outcome = Outcome.UNREPEATABLE
    else:
        outcome = Outcome.NOTHING_FOUND if runs.enough() else Outcome.UNCHECKABLE
    return LeakReport(
        outcome=outcome,
        strategy=strategy.name,
        strategy_key=identity,
        market_key=bars.fingerprint(),
        trial_keys=tuple(keys),
        variants=count,
        bars=len(bars),
        runs=runs.count,
        failed=runs.failed,
        invalid=runs.invalid,
        problem=runs.problem,
        unrepeatable=unrepeatable,
        first=min(leaks, key=lambda leak: leak.bar, default=None),
        largest=max(leaks, key=lambda leak: leak.size, default=None),
        found_by=tuple(method for method in Method if any(leak.method is method for leak in leaks)),
        changes=changes,
    )


def _look(
    runs: _Runs, first: int, last: int, places: list[int], seed: int
) -> tuple[list[Leak], Flags, int, list[bytes]]:
    """The leaks of some variants, which of them repeat themselves, how often they change, and the
    checksums of their signals.
    """
    bars, n = runs.bars, len(runs.bars)
    # Short series first. Only this helps against a memory that cannot be reset.
    shorter: tuple[int, Floats] | None = None
    changes: list[_Changes] = []
    for known in places:
        if known < 2:
            continue  # There are no bars without at least two of them.
        where = f"the first {known} of {n} bars"
        signals = runs.probe(Method.TAKEN_AWAY, bars[:known], first, last, where)
        if signals is None:
            continue
        if shorter is not None:
            # Each length with the next one says as much as each with the whole, in less memory.
            changes.append(
                _compare(Method.TAKEN_AWAY, *shorter, signals, _tolerance(signals, bars))
            )
        shorter = known, signals
    full, again = runs.whole(first, last, times=2)
    tolerance = _tolerance(full, bars)
    if shorter is not None:
        changes.append(_compare(Method.TAKEN_AWAY, *shorter, full, tolerance))
    for known in places:
        for future in Future:
            where = f"the first {known} of {n} bars and an invented future ({future})"
            other = with_future(bars, known, future, seed)
            signals = runs.probe(Method.REPLACED, other, first, last, where)
            if signals is not None:
                changes.append(_compare(Method.REPLACED, known, signals, full, tolerance))
    steady = _same(full, again, tolerance)
    suspected = np.zeros(last - first, dtype=np.bool_)
    for change in changes:
        suspected |= (change.sizes > tolerance).any(axis=0)
    # A rule that throws dice may give the same answer twice by chance.
    for _ in range(REPEATS if (suspected & steady).any() else 1):
        steady &= _same(full, runs.whole(first, last)[0], tolerance)
    found = _collected(changes, tolerance, suspected & steady, first)
    return found, steady, int(np.count_nonzero(np.diff(full))), checksums(full)


def copies(strategy: Strategy) -> Callable[[], Strategy]:
    """Copies of a strategy in its present state, or the same one again if it cannot be copied."""
    try:
        kept = copy.deepcopy(strategy)
    except Exception:
        return lambda: strategy
    return lambda: copy.deepcopy(kept)


def _places(bars: Bars, cuts: int, seed: int) -> list[int]:
    """Where to cut, as the number of bars that stay known, in rising order.

    The first two places are always among them. For half of the others the series is cut into equal
    sections, and one place is drawn in each. Equal steps would be worse: they can fall between the
    leaks of a rule that does something every 50 bars, every time. The rest lie directly before and
    after the largest moves and volumes: some rules look ahead before something rare, and others
    look one bar further once it has happened.
    """
    n = len(bars)
    edges = np.linspace(1, n, max(1, cuts - cuts // 2) + 1)
    drawn = np.random.default_rng([seed, n]).uniform(edges[:-1], edges[1:]).astype(np.int64)
    returns, volume = bars.returns(), np.nan_to_num(bars.volume[1:], nan=-1.0)
    orders = (np.argsort(returns), np.argsort(-returns), np.argsort(-volume))
    places = {1, 2, *np.minimum(drawn, n - 1).tolist()}
    # Take turns between the largest falls, rises and volumes until there are enough.
    for index in np.column_stack(orders).ravel().tolist():
        for known in (index + 1, index + 2):  # The move of return i happens in bar i + 1.
            if len(places) >= min(cuts, n - 1):
                return sorted(places)
            if known < n:
                places.add(known)
    return sorted(places)


def _run(strategy: Strategy, bars: Bars, first: int, last: int, where: str) -> Floats:
    try:
        return checked_signals(strategy, bars, first, last)
    except (Exception, SystemExit) as error:
        kind = _InvalidError if isinstance(error, StrategyError) else StrategyError
        raise kind(
            f"The strategy {strategy.name} failed with {where}: {type(error).__name__}: {error}"
        ) from error


def _tolerance(signals: Floats, bars: Bars) -> Floats:
    """The change of each variant that counts as rounding.

    It depends on the size of the positions, because a Sharpe ratio does not: positions of a
    billionth earn the same ratio as large ones. The last signal is never held and says nothing
    about the size. Changes so small that the engine sees no varying return do not count.
    """
    scale = np.abs(signals[:, :-1]).max(axis=1)
    invisible = ROUNDING / (1 + float(np.abs(bars.returns()).max()))
    result: Floats = np.maximum(TOLERANCE * scale, invisible)
    return result


def _same(one: Floats, other: Floats, tolerance: Floats) -> Flags:
    result: Flags = np.abs(one - other).max(axis=1) <= tolerance
    return result


def _compare(method: Method, known: int, one: Floats, other: Floats, tolerance: Floats) -> _Changes:
    """The earliest and the largest change of each variant in the signals of the known bars."""
    change = np.abs(one[:, :known] - other[:, :known])
    earliest = np.argmax(change > tolerance[:, None], axis=1)
    bars = np.stack([earliest, np.argmax(change, axis=1)])
    return _Changes(method, known, bars, np.take_along_axis(change.T, bars, axis=0))


def _collected(changes: list[_Changes], tolerance: Floats, wanted: Flags, first: int) -> list[Leak]:
    """For each wanted variant and each method the earliest and the largest change."""
    found = []
    for method in Method:
        some = [change for change in changes if change.method is method]
        if not some or not wanted.any():
            continue
        bars = np.concatenate([change.bars for change in some])
        sizes = np.concatenate([change.sizes for change in some])
        known = np.repeat([change.known for change in some], 2)
        counts = sizes > tolerance
        early = np.argmin(np.where(counts, bars, np.iinfo(np.int64).max), axis=0)
        large = np.argmax(sizes, axis=0)
        for row in np.flatnonzero(wanted & counts.any(axis=0)).tolist():
            for place in (int(early[row]), int(large[row])):
                found.append(
                    Leak(
                        method,
                        first + row,
                        int(bars[place, row]),
                        int(known[place]),
                        float(sizes[place, row]),
                    )
                )
    return found
