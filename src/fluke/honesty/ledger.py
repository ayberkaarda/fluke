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

from fluke import __version__

APPLICATION: Final = 0x464C554B
FORMAT: Final = 1
KEY_BYTES: Final = 32
WAIT_SECONDS: Final = 30.0
"""How long to wait for another program that writes to the same ledger."""

_SCHEMA: Final = """
CREATE TABLE entries (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    facts TEXT NOT NULL,
    trials BLOB NOT NULL,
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

    number: int
    """The entry in the ledger."""
    opened: datetime
    earlier: int
    """How often this study had opened a final period before. Only the first time it is new."""


class Ledger:
    """The ledger of one study. Use one for everything that belongs to the same question."""

    # Without a dictionary of its own no method of an open ledger can be replaced by accident.
    __slots__ = ("_digest", "_last", "_lock", "_openings", "_path", "_seen")

    def __init__(self, path: Path) -> None:
        """Open a ledger that exists, and check all of it."""
        self._path = path.resolve()  # The same file, also after a change of the folder.
        self._lock = threading.Lock()
        self._last = 0
        self._digest = bytes(KEY_BYTES)
        self._seen: dict[str, set[bytes]] = {}
        self._openings = 0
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
    ) -> Entry:
        """Add variants. When this returns, they are on the disk.

        `trials` has a checksum of the signals for each variant, and `first` is the number of the
        first one within the strategy.
        """
        if not trials or any(len(key) != KEY_BYTES for key in trials):
            raise ValueError("An entry needs a checksum of 32 bytes for each variant")
        about = {
            "strategy": strategy,
            "first": first,
            "costs": costs,
            "bars_per_year": bars_per_year,
        }
        return self._write(market, market_key, about, b"".join(trials))[0]

    def open_final(self, *, market: str, market_key: str, strategy: str, variant: int) -> Opening:
        """Note that the final period is looked at now. This is no new trial.

        When this returns, the entry is on the disk.
        """
        about = {"strategy": strategy, "variant": variant, "final": True}
        entry, written, openings = self._write(market, market_key, about, b"")
        return Opening(entry.number, written, openings - 1)

    def _write(
        self, market: str, market_key: str, about: dict[str, object], blob: bytes
    ) -> tuple[Entry, datetime, int]:
        """Add an entry. Returns it with its time and the number of openings so far."""
        written = datetime.now(UTC).replace(microsecond=0)
        facts = json.dumps(
            {
                "written": written.isoformat(),
                "version": __version__,
                "market": market,
                "market_key": market_key,
                **about,
            }
        )
        with self._lock, self._open() as connection:
            # From here on no other program can write, so the last entry stays the last one.
            connection.execute("BEGIN IMMEDIATE")
            self._read(connection)
            number, digest = self._last + 1, _digest(self._digest, facts, blob)
            connection.execute(
                "INSERT INTO entries VALUES (?, ?, ?, ?)", (number, facts, blob, digest)
            )
            connection.execute("COMMIT")
            self._add(number, facts, blob, digest)
            return Entry(number, digest.hex()), written, self._openings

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
            "SELECT number, facts, trials, digest FROM entries ORDER BY number"
        )
        for found, facts, blob, stated in rows:
            if found != number + 1:
                raise self._damaged(f"entry {number + 1} is missing")
            number, digest = found, _digest(digest, facts, blob)
            if stated != digest or len(blob) % KEY_BYTES:
                raise self._damaged(f"entry {number} was changed")
            if number == self._last and digest != self._digest:
                raise self._damaged("entries that were there before are gone or changed")
            if number > self._last:
                self._add(number, facts, blob, digest)
        if number < self._last:
            raise self._damaged("entries that were there before are gone or changed")
        # SQLite remembers the highest number that was ever used, also after a deletion.
        highest = connection.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'entries'"
        ).fetchone()
        if (0 if highest is None else highest[0]) != self._last:
            raise self._damaged("the last entries are missing")

    def _add(self, number: int, facts: str, blob: bytes, digest: bytes) -> None:
        about = json.loads(facts)
        self._openings += about.get("final", False)
        keys = self._seen.setdefault(about["market_key"], set())
        keys.update(blob[i : i + KEY_BYTES] for i in range(0, len(blob), KEY_BYTES))
        self._last, self._digest = number, digest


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


def _digest(before: bytes, facts: str, blob: bytes) -> bytes:
    text = facts.encode()
    return hashlib.sha256(before + len(text).to_bytes(8) + text + blob).digest()
