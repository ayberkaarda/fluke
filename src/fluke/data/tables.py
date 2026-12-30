"""Reads CSV files of the user. They are hostile input: everything is limited and checked."""

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import (
    COLUMNS,
    MAX_BARS,
    Bars,
    DataError,
    Finding,
    FindingKind,
    Market,
    Origin,
    wrong_values,
)
from fluke.data.checks import guess_calendar, inspect, moment

MAX_BYTES: Final = 200_000_000
MAX_LINE: Final = 4_000
MAX_COLUMNS: Final = 64
MAX_PROBLEMS: Final = 20

TIME_NAMES: Final = ("time", "date", "datetime", "timestamp", "open time", "open_time")
NUMBER: Final = re.compile(r"[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]{1,3})?")
EPOCH: Final = re.compile(r"[0-9]{9,16}")
UNITS: Final = {9: 1_000_000, 10: 1_000_000, 12: 1_000, 13: 1_000, 15: 1, 16: 1}
"""Microseconds in one unit of a time that has so many digits: seconds, milli- or microseconds."""
YEAR: Final = np.timedelta64(31_557_600, "s")


@dataclass(frozen=True)
class Problem:
    """A line that cannot be read."""

    line: int
    text: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.text}"


class TableError(DataError):
    """A file with its problems, each with the number of its line."""

    def __init__(self, problems: list[Problem], more: int = 0) -> None:
        self.problems = tuple(problems)
        rest = f"\n... and {more} more" if more > 0 else ""
        super().__init__("\n".join(map(str, problems)) + rest)


def read_csv(path: Path, name: str | None = None) -> Market:
    """Read prices with a header line. `time` or `date` and `close` are required."""
    with path.open("rb") as file:
        # The file may grow while it is read, so the reading itself is limited.
        content = file.read(MAX_BYTES + 1)
    bars, findings = parse(content)
    span = (bars.time[-1] - bars.time[0]) / YEAR
    return Market(
        name=name or path.stem,
        bars=bars,
        bars_per_year=float((len(bars) - 1) / span),
        origin=Origin(source="file of the user", checksum=hashlib.sha256(content).hexdigest()),
        findings=(*findings, *inspect(bars, guess_calendar(bars))),
    )


def parse(content: bytes) -> tuple[Bars, list[Finding]]:
    """Read the content of a CSV file."""
    if len(content) > MAX_BYTES:
        raise DataError(f"The file is larger than {MAX_BYTES} bytes")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        line = content.count(b"\n", 0, error.start) + 1
        raise TableError([Problem(line, "this is not UTF-8 text")]) from None
    lines = _records(text)
    header_line, header = next(lines, (1, []))
    places = _places(header_line, header)

    numbers: list[int] = []
    times: list[int] = []
    rows: list[list[float]] = []
    problems = _Problems()
    for line, record in lines:
        if len(numbers) >= MAX_BARS:
            raise TableError([Problem(line, f"there are more than {MAX_BARS} rows")])
        if len(record) != len(header):
            problems.add(line, f"{len(record)} values, but the header has {len(header)}")
            continue
        try:
            time = _time(record[places["time"]])
            row = [
                _number(column, record[places[column]]) if column in places else np.nan
                for column in COLUMNS
            ]
        except ValueError as error:
            problems.add(line, str(error))
            continue
        numbers.append(line)
        times.append(time)
        rows.append(row)
    problems.stop()
    if len(rows) < 2:
        raise TableError([Problem(header_line, "at least two rows with prices are needed")])
    return _build(numbers, times, np.array(rows))


class _Problems:
    """Collects problems. The message names the first ones and counts the rest."""

    def __init__(self) -> None:
        self.first: list[Problem] = []
        self.count = 0

    def add(self, line: int, text: str) -> None:
        self.count += 1
        if len(self.first) < MAX_PROBLEMS:
            self.first.append(Problem(line, text))

    def stop(self) -> None:
        if self.count > 0:
            raise TableError(self.first, self.count - len(self.first))


def _records(text: str) -> Iterator[tuple[int, list[str]]]:
    """The records with the number of their line. Empty lines are left out."""
    reader = csv.reader(_short_lines(text), delimiter=_separator(text), strict=True)
    while True:
        try:
            record = next(reader)
        except StopIteration:
            return
        except csv.Error as error:
            raise TableError([Problem(reader.line_num, f"broken CSV ({error})")]) from None
        if record:
            yield reader.line_num, [value.strip() for value in record]


def _separator(text: str) -> str:
    """The one with which the header names a time and a close, or else a comma."""
    header = text[: MAX_LINE + 1].split("\n", 1)[0].rstrip("\r")
    for separator in (",", ";"):
        try:
            names = next(csv.reader([header], delimiter=separator), [])
        except csv.Error:
            continue  # The reader of the whole file names the line.
        titles = {name.strip().lower() for name in names}
        if "close" in titles and not titles.isdisjoint(TIME_NAMES):
            return separator
    return ";" if ";" in header and "," not in header else ","


def _short_lines(text: str) -> Iterable[str]:
    for number, line in enumerate(io.StringIO(text, newline=""), 1):
        if len(line) > MAX_LINE:
            raise TableError([Problem(number, f"longer than {MAX_LINE} characters")])
        yield line


def _places(line: int, header: list[str]) -> dict[str, int]:
    """Where each column stands."""
    if len(header) > MAX_COLUMNS:
        raise TableError([Problem(line, f"more than {MAX_COLUMNS} columns")])
    places: dict[str, int] = {}
    for place, title in enumerate(header):
        name = title.lower()
        name = "time" if name in TIME_NAMES else name
        if name not in ("time", *COLUMNS):
            continue
        if name in places:
            raise TableError([Problem(line, f"two columns are called {name}")])
        places[name] = place
    missing = [name for name in ("time", "close") if name not in places]
    if missing:
        raise TableError([Problem(line, f"the header has no column {' and no '.join(missing)}")])
    return places


def _shown(value: str) -> str:
    """A value for a message: short and without control characters."""
    return ascii(value[:30])


def _number(column: str, value: str) -> float:
    if value == "" and column != "close":
        return np.nan
    if not NUMBER.fullmatch(value):
        raise ValueError(f"the {column} {_shown(value)} is not a number")
    number = float(value)
    if not np.isfinite(number):
        raise ValueError(f"the {column} {_shown(value)} is too large")
    return number


def _time(value: str) -> int:
    """Microseconds since 1970. A time without a zone is read as UTC."""
    if EPOCH.fullmatch(value) and len(value) in UNITS:
        return int(value) * UNITS[len(value)]
    try:
        time = datetime.fromisoformat(value)
        time = time.replace(tzinfo=UTC) if time.tzinfo is None else time.astimezone(UTC)
    except (ValueError, OverflowError):
        raise ValueError(
            f"the time {_shown(value)} is not like 2026-01-31 or 2026-01-31T12:00"
        ) from None
    since = time - datetime(1970, 1, 1, tzinfo=UTC)
    return (since.days * 86_400 + since.seconds) * 1_000_000 + since.microseconds


def _build(lines: list[int], times: list[int], table: Floats) -> tuple[Bars, list[Finding]]:
    """Check the rows against each other and make bars of them."""
    line = np.array(lines)
    time = np.array(times, dtype="datetime64[us]")
    findings: list[Finding] = []
    if time[0] > time[-1]:
        line, time, table = line[::-1], time[::-1], table[::-1]
        findings.append(
            Finding(
                kind=FindingKind.REVERSED,
                time=moment(time[0]),
                detail="the newest bar came first; the order was turned round",
            )
        )
    problems = _Problems()
    for bad, reason in wrong_values(*table.T):
        for i in np.flatnonzero(bad):
            problems.add(int(line[i]), reason)
    distance = np.diff(time)
    again = distance == np.timedelta64(0, "us")
    same = ((table[1:] == table[:-1]) | (np.isnan(table[1:]) & np.isnan(table[:-1]))).all(axis=1)
    for i in np.flatnonzero(again & ~same):
        problems.add(int(line[i + 1]), f"other prices for the same time as line {line[i]}")
    for i in np.flatnonzero(distance < np.timedelta64(0, "us")):
        problems.add(int(line[i + 1]), f"not in the order of time, compare line {line[i]}")
    problems.stop()

    findings += [
        Finding(
            kind=FindingKind.DUPLICATE,
            time=moment(time[i + 1]),
            detail=f"line {line[i + 1]} repeats line {line[i]} and was left out",
        )
        for i in np.flatnonzero(again)
    ]
    keep = np.concatenate([[True], ~again])
    return Bars(time[keep], *table[keep].T), findings
