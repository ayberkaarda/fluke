"""Downloads daily industry returns from the data library of Kenneth R. French.

The page of the library allows statistics, charts and figures and forbids redistribution, see
docs/data.md. The files stay on this computer.
"""

import hashlib
import io
import re
import zipfile
import zlib
from datetime import UTC, date, datetime
from typing import Final

import httpx
import numpy as np

from fluke.data.bars import Bars, DataError, Finding, FindingKind, Market, Origin
from fluke.data.checks import Calendar, inspect, moment

HOST: Final = "https://mba.tuck.dartmouth.edu"
TERMS: Final = f"{HOST}/pages/faculty/ken.french/data_library.html"
SETS: Final = (5, 10, 12, 17, 30, 38, 48, 49)
MAX_DOWNLOAD: Final = 20_000_000
MAX_CONTENT: Final = 100_000_000
MAX_ENTRIES: Final = 16
"""Files in the archive before it is even opened. More would only fill the memory."""
TRADING_DAYS: Final = 252.0

SECTION: Final = "Average Value Weighted Returns -- Daily"
DAY: Final = re.compile(r"[0-9]{8}")
RETURN: Final = re.compile(r"-?[0-9]{1,4}\.[0-9]{1,4}")
NAME: Final = re.compile(r"[A-Za-z0-9 ]{1,20}")
MISSING: Final = (-99.99, -999.0)


def address(industries: int) -> str:
    """Where the file with this number of industries is."""
    if industries not in SETS:
        raise ValueError(f"There are files with {', '.join(map(str, SETS))} industries")
    return f"{HOST}/pages/faculty/ken.french/ftp/{industries}_Industry_Portfolios_daily_CSV.zip"


def download(
    industries: int, now: datetime, transport: httpx.BaseTransport | None = None
) -> list[Market]:
    """Fetch one file and return a market for each industry."""
    url = address(industries)
    content = _fetch(url, transport)
    text = _unpack(content)
    origin = Origin(
        source="Kenneth R. French data library",
        address=url,
        checksum=hashlib.sha256(content).hexdigest(),
        downloaded=now.astimezone(UTC),
    )
    markets = read(text, origin)
    if len(markets) != industries:
        raise DataError(f"The file has {len(markets)} industries and not {industries}")
    return markets


def _fetch(url: str, transport: httpx.BaseTransport | None) -> bytes:
    """Get a file. A redirect to another place is an error, and so is a file that is too large."""
    content = bytearray()
    # Compressed answers are refused: they could grow beyond the limit while they are unpacked.
    plain = {"accept-encoding": "identity"}
    try:
        with (
            httpx.Client(
                transport=transport, timeout=60, follow_redirects=False, headers=plain
            ) as client,
            client.stream("GET", url) as response,
        ):
            if response.status_code != httpx.codes.OK:
                raise DataError(f"The server answered {response.status_code} for {url}")
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise DataError("The server sent a compressed answer that nobody asked for")
            for part in response.iter_raw():
                content += part
                if len(content) > MAX_DOWNLOAD:
                    raise DataError(f"The file is larger than {MAX_DOWNLOAD} bytes")
    except httpx.HTTPError as error:
        raise DataError(f"The download of {url} failed: {error}") from error
    return bytes(content)


def _unpack(content: bytes) -> str:
    """The only file of the archive, read in memory. Nothing is unpacked to the disk."""
    if content.count(b"PK\x01\x02") > MAX_ENTRIES:
        raise DataError("The archive does not hold exactly one CSV file")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) != 1 or not entries[0].filename.lower().endswith(".csv"):
                raise DataError("The archive does not hold exactly one CSV file")
            # Only these methods unpack no more than was asked for. Others fill the memory first.
            if entries[0].compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise DataError("The archive uses an unusual compression")
            with archive.open(entries[0]) as file:
                # The size in the archive may be a lie, so the reading itself is limited.
                text = file.read(MAX_CONTENT + 1)
    except (
        zipfile.BadZipFile,
        zlib.error,
        NotImplementedError,
        RuntimeError,
        EOFError,
    ) as error:
        raise DataError("The download is not a readable ZIP archive") from error
    if len(text) > MAX_CONTENT:
        raise DataError(f"The unpacked file is larger than {MAX_CONTENT} bytes")
    try:
        return text.decode("ascii")
    except UnicodeDecodeError as error:
        raise DataError("The file has characters that were never in this format") from error


def read(text: str, origin: Origin) -> list[Market]:
    """Read the value-weighted daily returns, in percent, as indices that start at 100."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == SECTION]
    if len(starts) != 1 or starts[0] + 1 >= len(lines):
        raise DataError(f'The file has not exactly one part "{SECTION}"')
    first = starts[0] + 1
    names = [name.strip() for name in lines[first].split(",")][1:]
    if not names or len(set(names)) != len(names) or not all(map(NAME.fullmatch, names)):
        raise DataError(f"Line {first + 1}: these are not the names of industries")

    days: list[str] = []
    rows: list[list[float]] = []
    ended = False
    for number, line in enumerate(lines[first + 1 :], first + 2):
        if not line.strip():
            ended = True
            continue
        if ended:
            if DAY.fullmatch(line.split(",")[0].strip()):
                raise DataError(f"Line {number} goes on with returns after an empty line")
            break
        day, *values = (value.strip() for value in line.split(","))
        if not DAY.fullmatch(day) or len(values) != len(names):
            raise DataError(f"Line {number} is not a day with {len(names)} returns")
        if not all(map(RETURN.fullmatch, values)):
            raise DataError(f"Line {number} has a return that is not a number with a point")
        try:
            days.append(date.fromisoformat(day).isoformat())
        except ValueError:
            raise DataError(f"Line {number} has a day that does not exist") from None
        rows.append([float(value) for value in values])
    if len(rows) < 2:
        raise DataError("The file has no returns")
    time = np.array(days, dtype="datetime64[us]")
    table = np.array(rows)
    return [
        _market(f"french-{len(names)}-{name}", time, table[:, i], origin)
        for i, name in enumerate(names)
    ]


def _market(name: str, time: np.ndarray, percent: np.ndarray, origin: Origin) -> Market:
    """One industry, from the first day after which no return is missing."""
    findings: list[Finding] = []
    gaps = np.flatnonzero(np.isin(percent, MISSING))
    if len(gaps) > 0:
        begin = int(gaps[-1]) + 1
        findings.append(
            Finding(
                kind=FindingKind.MISSING_VALUE,
                time=moment(time[gaps[-1]]),
                detail=f"{len(gaps)} returns are missing; the {begin} days up to here are left out",
            )
        )
        time, percent = time[begin:], percent[begin:]
    if len(percent) < 2 or (percent <= -100).any():
        raise DataError(f"The returns of {name} cannot be used")
    # The first return led to the first close, so it only sets the level of the index.
    bars = Bars.from_closes(time, 100 * np.cumprod(1 + percent / 100))
    return Market(
        name=name,
        bars=bars,
        bars_per_year=TRADING_DAYS,
        origin=origin,
        findings=(*findings, *inspect(bars, Calendar.WORKDAYS)),
    )
