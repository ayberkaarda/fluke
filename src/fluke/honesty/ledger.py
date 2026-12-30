"""The list of all variants that were ever tested in a study.

The best of many tries looks good by chance alone, so a result means nothing without the number of
tries. The engine writes every variant here before it computes a result.

A ledger is one SQLite file. Each entry contains the checksum of the one before it, so a changed,
missing or inserted entry is noticed. That protects against accidents, not against somebody who
writes the whole file anew, puts an older copy in its place, or starts a second ledger in secret.
"""

import hashlib
import json
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, Self

import numpy as np

from fluke import __version__
from fluke.compiled import Floats
from fluke.data.bars import Marks
from fluke.honesty.dependence import GROUPS

APPLICATION: Final = 0x464C554B
FORMAT: Final = 2
KEY_BYTES: Final = 32
MEASURES: Final = GROUPS + 1
"""Numbers that are kept of each result: the sums of the returns in groups, and their deviation."""
MOST_MARKS: Final = 65_536
"""Marks that are kept of one market. Of longer ones every second, fourth, ... is kept."""
KNOWN_SHARE: Final = 0.01
"""A final period is not new if more than this share of its bars was used before."""
WAIT_SECONDS: Final = 30.0
"""How long to wait for another program that writes to the same ledger."""

_SCHEMA: Final = """
CREATE TABLE entries (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    facts TEXT NOT NULL,
    trials BLOB NOT NULL,
    data BLOB NOT NULL,
    digest BLOB NOT NULL
) STRICT
"""


class LedgerError(ValueError):
    """The ledger cannot be used, so there are no results either."""


@dataclass(frozen=True)
class Entry:
    """Where the variants of a result stand in the ledger."""

    number: int
    digest: str
    """Checksum of this entry and, through it, of all entries before."""


@dataclass(frozen=True)
class Opening:
    """When the final period of a study was looked at."""

    entry: Entry
    opened: datetime
    earlier: int
    """How often this study had opened a final period before."""
    known: float
    """Share of its bars that the study had used before, in a search or in a final period."""

    @property
    def is_new(self) -> bool:
        """Whether the study had not seen these bars. A few at the start do not matter."""
        return self.known <= KNOWN_SHARE


@dataclass(frozen=True)
class FinalOutcome:
    """What one variant reached in a final period that was new."""

    trial: tuple[str, str]
    """The market of the search and the checksum of the signals there."""
    opened: datetime
    value: float
    """The p-value, as it counted in the verdict."""


@dataclass(frozen=True, eq=False)
class Measured:
    """What the ledger keeps of the results in one market, one row for each variant."""

    sums: Floats
    """Sums of the returns of neighbouring bars, in groups of the same length."""
    deviations: Floats
    """Standard deviation of the returns per bar, or 0 if they do not vary."""
    keys: tuple[bytes, ...]
    missing: int
    """Variants without a result, for example after a crash."""


class Ledger:
    """The ledger of one study. Use one for everything that belongs to the same question."""

    # Without a dictionary of its own no method of an open ledger can be replaced by accident.
    __slots__ = (
        "_digest",
        "_digests",
        "_last",
        "_lock",
        "_marks",
        "_measured",
        "_openings",
        "_outcomes",
        "_path",
        "_seen",
        "_unfinished",
    )

    def __init__(self, path: Path) -> None:
        """Open a ledger that exists, and check all of it."""
        self._path = path.resolve()  # The same file, also after a change of the folder.
        self._lock = threading.Lock()
        self._last = 0
        self._digest = bytes(KEY_BYTES)
        self._seen: dict[str, set[bytes]] = {}
        self._digests: list[str] = []
        self._marks: list[tuple[int, Marks]] = []
        self._measured: dict[str, dict[str, set[bytes]]] = {}
        self._openings: list[tuple[int, datetime]] = []
        self._outcomes: list[FinalOutcome] = []
        self._unfinished: dict[int, tuple[tuple[str, str], Opening]] = {}
        self._refresh()

    @classmethod
    def new(cls, path: Path) -> Self:
        """Start a ledger. A file that is already there is never replaced, except an empty one.

        An empty file is what a crash right after the start of this function leaves.
        """
        try:
            with path.open("ab") as file:
                used = file.tell() > 0
        except OSError as error:
            raise LedgerError(f"{path} cannot be made: {error}") from error
        if used:
            raise LedgerError(f"{path} exists already. Open it, or use another name")
        try:
            with closing(_connect(path)) as connection:
                # If two programs start the same ledger, the second one finds a table and fails.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(_SCHEMA)
                connection.execute(f"PRAGMA application_id = {APPLICATION}")
                connection.execute(f"PRAGMA user_version = {FORMAT}")
                connection.execute("COMMIT")
        except sqlite3.Error as error:
            raise LedgerError(f"{path} cannot be made: {error}") from error
        return cls(path)

    @property
    def path(self) -> Path:
        """The file."""
        return self._path

    def record(
        self,
        *,
        market: str,
        market_key: str,
        strategy: str,
        first: int,
        costs: str,
        bars_per_year: float,
        trials: Sequence[bytes],
        marks: Marks | None = None,
    ) -> Entry:
        """Add variants. When this returns, they are on the disk.

        `trials` has a checksum of the signals for each variant, and `first` is the number of the
        first one within the strategy. `marks` are the ones of the bars. They are kept once for
        each market, so that a later final period with the same bars is not taken as new.
        """
        if not trials or any(len(key) != KEY_BYTES for key in trials):
            raise ValueError("An entry needs a checksum of 32 bytes for each variant")
        about = {
            "strategy": strategy,
            "first": first,
            "costs": costs,
            "bars_per_year": bars_per_year,
        }
        blob = b"".join(trials)
        return self._write(market, market_key, about, blob, marks=marks)[0]

    def measure(
        self, *, market: str, market_key: str, costs: str, trials: Sequence[bytes], rows: Floats
    ) -> Entry:
        """Add what variants reached that are written down already.

        `rows` has the sums of the groups and the deviation of each. A result that is there
        already for the same market, signals and costs is not kept again.
        """
        if rows.shape != (len(trials), MEASURES):
            raise ValueError("There must be one row of results for each variant")
        if not self.knows(market_key, trials):
            raise ValueError("Only variants in the ledger can have results")
        have = self._measured.get(market_key, {}).get(costs, set())
        new = {key: number for number, key in enumerate(trials) if key not in have}
        about = {"costs": costs, "measured": len(new)}
        data = rows[list(new.values())].astype(_ROW).tobytes()
        return self._write(market, market_key, about, b"".join(new), data=data)[0]

    def open_final(
        self,
        *,
        market: str,
        market_key: str,
        strategy: str,
        variant: int,
        marks: Marks,
        plan: str = "",
    ) -> Opening:
        """Note that the final period is looked at now. This is no new trial.

        `marks` are the ones of the final bars. When this returns, the entry is on the disk.

        `plan` is a checksum of everything that decides about the result: the code and settings of
        the strategy, its signals in the search, and the costs. If the same plan was opened in the
        same bars before and never came to an outcome, the program was stopped on the way. Nobody
        has seen a result, and the same one would come out, so the old opening goes on.
        """
        with self._lock:
            self._refresh()
            for stated, opening in self._unfinished.values():
                if plan and stated == (market_key, plan):
                    return opening
        about = {"strategy": strategy, "variant": variant, "final": True, "plan": plan}
        entry, written, known = self._write(market, market_key, about, b"", marks=marks)
        with self._lock:
            earlier = sum(number < entry.number for number, _ in self._openings)
        return Opening(entry, written, earlier, known)

    def close_final(self, opening: Opening, *, market_key: str, trial: bytes, value: float) -> None:
        """Note what a variant reached in the final period, so that it cannot be forgotten.

        `market_key` and `trial` are the ones of the search.
        """
        if not opening.is_new:
            raise ValueError("What was reached in bars that were known before says nothing")
        about = {
            "opening": opening.entry.number,
            "opened": opening.opened.isoformat(),
            "trial": trial.hex(),
            "value": value,
        }
        self._write("", market_key, about, b"")

    @property
    def openings(self) -> tuple[datetime, ...]:
        """When the study opened a final period, each time."""
        with self._lock:
            self._refresh()
            return tuple(opened for _, opened in self._openings)

    def outcomes(self, market_key: str, trial: bytes) -> list[FinalOutcome]:
        """What a variant of the search reached in new final periods."""
        with self._lock:
            self._refresh()
            wanted = (market_key, trial.hex())
            return [outcome for outcome in self._outcomes if outcome.trial == wanted]

    def holds(self, entry: Entry) -> bool:
        """Whether this very entry is in the ledger. An entry of another ledger is not."""
        with self._lock:
            self._refresh()
            found = self._digests[entry.number - 1 : entry.number] if entry.number > 0 else []
            return found == [entry.digest]

    def _write(
        self,
        market: str,
        market_key: str,
        about: dict[str, object],
        blob: bytes,
        *,
        data: bytes = b"",
        marks: Marks | None = None,
    ) -> tuple[Entry, datetime, float]:
        """Add an entry. Returns it with its time and the share of the marks that were known."""
        written = datetime.now(UTC).replace(microsecond=0)
        known = 0.0
        with self._lock, self._open() as connection:
            # From here on no other program can write, so the last entry stays the last one.
            connection.execute("BEGIN IMMEDIATE")
            self._read(connection)
            if marks is not None:
                if "final" in about:
                    known = self._known(marks)
                    about = {**about, "known": known}
                if "final" in about or market_key not in self._seen:
                    every, kept = _thinned(marks)
                    about, data = {**about, "every": every}, kept.astype("<u8").tobytes()
            facts = json.dumps(
                {
                    "written": written.isoformat(),
                    "version": __version__,
                    "market": market,
                    "market_key": market_key,
                    **about,
                }
            )
            number, digest = self._last + 1, _digest(self._digest, facts, blob, data)
            connection.execute(
                "INSERT INTO entries VALUES (?, ?, ?, ?, ?)", (number, facts, blob, data, digest)
            )
            connection.execute("COMMIT")
            self._add(number, facts, blob, data, digest)
            return Entry(number, digest.hex()), written, known

    def _known(self, marks: Marks) -> float:
        """The largest share of these marks that one market or final period in the ledger has."""
        largest = 0.0
        for every, kept in self._marks:
            asked = marks[marks % np.uint64(every) == 0]
            if len(asked):
                largest = max(largest, float(np.isin(asked, kept).mean()))
        return largest

    def measured(self, costs: str) -> dict[str, Measured]:
        """The results of all variants by market, with these costs if there are any.

        Otherwise the last ones with other costs are taken, and the ones without costs only if
        nothing else is there.
        """
        found: dict[str, dict[bytes, tuple[int, Floats]]] = {}
        with self._lock:
            with self._open() as connection:
                connection.execute("BEGIN")
                self._read(connection)
                entries = connection.execute(
                    "SELECT facts, trials, data FROM entries ORDER BY number"
                ).fetchall()
            seen = {market: len(keys) for market, keys in self._seen.items()}
        for facts, blob, data in entries:
            about = json.loads(facts)
            if "measured" not in about:
                continue
            paid = any(json.loads(about["costs"]).values())
            rank = 2 if about["costs"] == costs else int(paid)
            rows = np.frombuffer(data, dtype=_ROW).reshape(-1, MEASURES).astype(np.float64)
            market = found.setdefault(about["market_key"], {})
            for key, row in zip(_split(blob), rows, strict=True):
                if key not in market or market[key][0] <= rank:
                    market[key] = (rank, row)
        result = {}
        for name, count in seen.items():
            kept = found.get(name, {})
            table = np.array([row for _, row in kept.values()]).reshape(-1, MEASURES)
            result[name] = Measured(table[:, :-1], table[:, -1], tuple(kept), count - len(kept))
        return result

    def trials(self, market_key: str | None = None) -> int:
        """How many different variants were tested, in one market or in all of them.

        The same signals in the same market count once, whatever their name, their costs and the
        number of runs. In another market, or in a longer part of the same one, they count again.
        """
        total, in_market = self.counts("" if market_key is None else market_key)
        return total if market_key is None else in_market

    def counts(self, market_key: str) -> tuple[int, int]:
        """The trials in all markets and in this one, both at the same moment."""
        with self._lock:
            self._refresh()
            total = sum(len(keys) for keys in self._seen.values())
            return total, len(self._seen.get(market_key, ()))

    def knows(self, market_key: str, trials: Sequence[bytes]) -> bool:
        """Whether all of these variants were written down for this market."""
        with self._lock:
            self._refresh()
            return self._seen.get(market_key, set()).issuperset(trials)

    def _refresh(self) -> None:
        with self._open() as connection:
            # One view for all questions, also while another program writes.
            connection.execute("BEGIN")
            self._read(connection)

    @contextmanager
    def _open(self) -> Iterator[sqlite3.Connection]:
        """A connection for one task. Nothing stays open, so nothing is lost in a crash."""
        try:
            with closing(_connect(self._path)) as connection:
                yield connection
        except sqlite3.OperationalError as error:
            if error.sqlite_errorcode & 0xFF == sqlite3.SQLITE_BUSY:
                raise LedgerError(
                    f"Another program has used {self._path} for {WAIT_SECONDS:g} seconds. "
                    "Nothing was written"
                ) from error
            if not self._path.exists():
                raise LedgerError(f"There is no ledger {self._path}") from error
            raise LedgerError(f"{self._path} cannot be used: {error}") from error
        except sqlite3.DatabaseError as error:
            raise self._damaged(str(error)) from error

    def _damaged(self, reason: str) -> LedgerError:
        return LedgerError(
            f"The ledger {self._path} is damaged ({reason}). There are no results without it. "
            "Put back a copy, or start a new study and say that the older trials were lost"
        )

    def _read(self, connection: sqlite3.Connection) -> None:
        """Check all entries, and take over those that came since the last time.

        The old ones are checked each time, too. Somebody may have changed them meanwhile.
        """
        marks = [connection.execute(f"PRAGMA {name}").fetchone()[0] for name in _MARKS]
        if marks != [APPLICATION, FORMAT]:
            if self._path.stat().st_size == 0:
                raise LedgerError(
                    f"{self._path} is empty. If it never held trials, start a new ledger there"
                )
            raise LedgerError(f"{self._path} is not a ledger of this version of Fluke")
        number, digest = 0, bytes(KEY_BYTES)
        rows = connection.execute(
            "SELECT number, facts, trials, data, digest FROM entries ORDER BY number"
        )
        for found, facts, blob, data, stated in rows:
            if found != number + 1:
                raise self._damaged(f"entry {number + 1} is missing")
            number, digest = found, _digest(digest, facts, blob, data)
            if stated != digest or len(blob) % KEY_BYTES:
                raise self._damaged(f"entry {number} was changed")
            if number == self._last and digest != self._digest:
                raise self._damaged("entries that were there before are gone or changed")
            if number > self._last:
                self._add(number, facts, blob, data, digest)
        if number < self._last:
            raise self._damaged("entries that were there before are gone or changed")
        # SQLite remembers the highest number that was ever used, also after a deletion.
        highest = connection.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'entries'"
        ).fetchone()
        if (0 if highest is None else highest[0]) != self._last:
            raise self._damaged("the last entries are missing")

    def _add(self, number: int, facts: str, blob: bytes, data: bytes, digest: bytes) -> None:
        about = json.loads(facts)
        market = about["market_key"]
        if "first" in about:
            self._seen.setdefault(market, set()).update(_split(blob))
        if "measured" in about:
            costs = self._measured.setdefault(market, {})
            costs.setdefault(about["costs"], set()).update(_split(blob))
        if "every" in about:
            self._marks.append((about["every"], np.frombuffer(data, dtype="<u8")))
        if "final" in about:
            written = datetime.fromisoformat(about["written"])
            if about.get("plan"):
                entry = Entry(number, digest.hex())
                opening = Opening(entry, written, len(self._openings), about["known"])
                self._unfinished[number] = ((market, about["plan"]), opening)
            self._openings.append((number, written))
        if "opening" in about:
            opened = datetime.fromisoformat(about["opened"])
            outcome = FinalOutcome((market, about["trial"]), opened, about["value"])
            self._outcomes.append(outcome)
            self._unfinished.pop(about["opening"], None)
        self._last, self._digest = number, digest
        self._digests.append(digest.hex())


_ROW: Final = "<f4"
_MARKS: Final = ("application_id", "user_version")


def _connect(path: Path) -> sqlite3.Connection:
    """Open a file that exists. Without `mode=rw` SQLite would silently make an empty one."""
    uri = f"{path.resolve().as_uri()}?mode=rw"
    connection = sqlite3.connect(uri, uri=True, timeout=WAIT_SECONDS, autocommit=True)
    try:
        connection.execute("PRAGMA synchronous = FULL")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def _split(blob: bytes) -> list[bytes]:
    return [blob[i : i + KEY_BYTES] for i in range(0, len(blob), KEY_BYTES)]


def _thinned(marks: Marks) -> tuple[int, Marks]:
    """At most so many marks as are kept. The choice depends on the marks alone.

    So the same bars are kept in each series that has them.
    """
    every = 1
    while len(marks) > MOST_MARKS:
        every *= 2
        marks = marks[marks % np.uint64(every) == 0]
    return every, marks


def _digest(before: bytes, facts: str, blob: bytes, data: bytes) -> bytes:
    text = facts.encode()
    sizes = len(text).to_bytes(8) + len(blob).to_bytes(8)
    return hashlib.sha256(before + sizes + text + blob + data).digest()
