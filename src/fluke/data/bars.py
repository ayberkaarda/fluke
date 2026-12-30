"""Prices of one instrument, and what is known about them."""

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Final, Self

import numpy as np
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict

from fluke.compiled import Flags, Floats

type Times = NDArray[np.datetime64]
type Marks = NDArray[np.uint64]

COLUMNS: Final = ("open", "high", "low", "close", "volume")
MAX_BARS: Final = 2_000_000
MIN_PRICE: Final = 1e-100
MAX_PRICE: Final = 1e100
MAX_MOVE: Final = 1000.0
"""A close is at most this many times the one before, or this part of it. Within these limits no
return rounds to a total loss and no metric of the engine overflows."""
MAX_VOLUME: Final = 1e100
MAX_BARS_PER_YEAR: Final = 1_000_000


class DataError(ValueError):
    """The prices cannot be used. The message says where and why."""


def _frozen[T: np.generic](values: NDArray[T]) -> NDArray[T]:
    """A copy that nobody can make writable again, because its memory is an immutable object."""
    return np.frombuffer(values.tobytes(), dtype=values.dtype)


@dataclass(frozen=True, eq=False)
class Bars:
    """Bars in the order of time. This is all that a strategy gets to see.

    `time` is the moment in UTC at which a bar opens. A source that gives no open, high, low or
    volume has NaN there; `close` is always a price.
    """

    time: Times
    open: Floats
    high: Floats
    low: Floats
    close: Floats
    volume: Floats

    def __post_init__(self) -> None:
        for name in ("time", *COLUMNS):
            array = np.asarray(
                getattr(self, name), dtype="datetime64[us]" if name == "time" else np.float64
            )
            if array.ndim != 1 or len(array) != len(self.time):
                raise DataError(f"The column {name} does not have one value for each bar")
            if name != "time":
                # One form for each value, so that the same bars always have the same checksum.
                array = np.where(np.isnan(array), np.nan, array + 0.0)
            object.__setattr__(self, name, _frozen(array))
        if not 2 <= len(self) <= MAX_BARS:
            raise DataError(f"There are {len(self)} bars, allowed are 2 to {MAX_BARS}")
        if np.isnat(self.time).any():
            raise DataError(f"Bar {_first(np.isnat(self.time))} has no time")
        late = np.diff(self.time) <= np.timedelta64(0, "us")
        if late.any():
            raise DataError(f"Bar {_first(late) + 1} is not later than the bar before it")
        for bad, reason in wrong_values(self.open, self.high, self.low, self.close, self.volume):
            if bad.any():
                raise DataError(f"Bar {_first(bad)}: {reason}")

    def __len__(self) -> int:
        return len(self.time)

    def __getitem__(self, part: slice) -> Self:
        return type(self)(self.time[part], *(getattr(self, name)[part] for name in COLUMNS))

    @classmethod
    def from_closes(cls, time: Times, close: Floats) -> Self:
        """Bars of a source that gives nothing but one price for each time."""
        unknown = np.full(len(close), np.nan)
        return cls(time, unknown, unknown, unknown, close, unknown)

    def fingerprint(self) -> str:
        """A checksum of all values. Other bars have another one."""
        digest = hashlib.sha256(self.time.tobytes())
        for name in COLUMNS:
            digest.update(getattr(self, name).tobytes())
        return digest.hexdigest()

    def marks(self) -> Marks:
        """A number for each return that is not 0, made of its time and its size.

        They tell whether two series share bars, whatever their names and their lengths. A price
        that was multiplied by a constant gives the same marks.
        """
        returns = self.returns()
        moved = returns != 0
        time = self.time[1:][moved].astype(np.int64).astype(np.uint64)
        size = np.round(returns[moved] * 1e9).astype(np.int64).astype(np.uint64)
        return _mixed(_mixed(time) ^ size)

    def returns(self) -> Floats:
        """The relative change from each close to the next, one value less than there are bars."""
        return self.close[1:] / self.close[:-1] - 1.0


def _mixed(values: Marks) -> Marks:
    """Spread the numbers evenly, so that the same ones are found and others hardly ever agree.

    This is the last step of the generator SplitMix64. It is no protection against intent.
    """
    values = (values ^ (values >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    values = (values ^ (values >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    return values ^ (values >> np.uint64(31))


def _first(flags: Flags) -> int:
    return int(np.argmax(flags))


_OUTSIDE: Final = f"is not a price from {MIN_PRICE:g} to {MAX_PRICE:g}"


def _is_price(values: Floats) -> Flags:
    """NaN is no price."""
    return (values >= MIN_PRICE) & (values <= MAX_PRICE)


def wrong_values(
    open_: Floats, high: Floats, low: Floats, close: Floats, volume: Floats
) -> list[tuple[Flags, str]]:
    """Which bars break a rule, with the reason, for every rule."""
    found: list[tuple[Flags, str]] = [(~_is_price(close), f"the close {_OUTSIDE}")]
    for name, values in (("open", open_), ("high", high), ("low", low)):
        found.append((~np.isnan(values) & ~_is_price(values), f"the {name} {_OUTSIDE}"))
    bad = ~np.isnan(volume) & ~((volume >= 0) & (volume <= MAX_VOLUME))
    found.append((bad, f"the volume is not a number from 0 to {MAX_VOLUME:g}"))
    # Comparisons with NaN are false, so an unknown value breaks no rule.
    outside = (low > high) | (open_ > high) | (close > high) | (open_ < low) | (close < low)
    found.append((outside, "open or close is not between low and high"))
    usable = np.where(_is_price(close), close, np.nan)
    move = np.concatenate([[1.0], usable[1:] / usable[:-1]])
    found.append(
        (
            (move > MAX_MOVE) | (move < 1 / MAX_MOVE),
            f"the close is more than {MAX_MOVE:g} times the one before, or less than that part",
        )
    )
    return found


class FindingKind(StrEnum):
    """What can be odd about prices that are still usable."""

    MISSING_BARS = "missing-bars"
    MISSING_DAYS = "missing-days"
    """Weekdays without a bar. Most of them are holidays."""
    DUPLICATE = "duplicate"
    PRICE_JUMP = "price-jump"
    MISSING_VALUE = "missing-value"
    REVERSED = "reversed"


class Finding(BaseModel):
    """Something odd in the prices. It is listed and never repaired silently."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: FindingKind
    time: datetime
    """The bar where it was found; for missing bars the last one before the gap."""
    detail: str


class Origin(BaseModel):
    """Where the prices come from."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    address: str | None = None
    checksum: str | None = None
    """SHA-256 of the file that was read."""
    downloaded: datetime | None = None
    synthetic: bool = False
    """True only for prices that this program made up. Others must not be passed on."""


@dataclass(frozen=True, eq=False)
class Truth:
    """The true answer of a market whose signal is known."""

    description: str
    """The settings that made the market, as JSON."""
    sharpe: float | None
    """Annual Sharpe ratio before costs that a follower of the planted signal expects, or 0 if
    there is no signal to follow. None if the answer holds only on average over many worlds, as
    for a real market in another order."""
    signal: Floats | None = None
    """The planted signal of each bar. It is known at the close of the bar."""

    def __post_init__(self) -> None:
        if self.signal is not None:
            object.__setattr__(self, "signal", _frozen(np.asarray(self.signal, dtype=np.float64)))


@dataclass(frozen=True, eq=False)
class Market:
    """Bars with their origin. Strategies get the bars only, never the true answer."""

    name: str
    bars: Bars
    bars_per_year: float
    origin: Origin
    findings: tuple[Finding, ...] = field(default=())
    truth: Truth | None = None

    def __post_init__(self) -> None:
        if not 0 < self.bars_per_year <= MAX_BARS_PER_YEAR:
            raise DataError(f"The bars per year are not between 0 and {MAX_BARS_PER_YEAR}")
        signal = None if self.truth is None else self.truth.signal
        if signal is not None and len(signal) != len(self.bars):
            raise DataError("The planted signal does not have one value for each bar")
