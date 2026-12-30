import contextlib
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from fluke.data import tables
from fluke.data.bars import Bars, DataError, FindingKind
from fluke.data.checks import Calendar, guess_calendar, inspect, moment
from fluke.data.tables import TableError, parse, read_csv
from tests.worlds import from_closes


def rows(*lines: str, header: str = "date,close") -> bytes:
    return "\n".join([header, *lines]).encode()


def problems(content: bytes) -> list[str]:
    with pytest.raises(TableError) as error:
        parse(content)
    return str(error.value).splitlines()


def test_reads_all_columns_in_any_order() -> None:
    header = "Volume;Close;Low;High;Open;Timestamp;Note"
    content = rows(
        "5;2;1;3;1.5;2024-01-02T10:00:00+03:00;=1+1", ";3;;;;1704182400;<b>", header=header
    )
    bars, findings = parse(b"\xef\xbb\xbf" + content.replace(b"\n", b"\r\n") + b"\r\n\r\n")
    assert findings == []
    times = ["2024-01-02T07:00", "2024-01-02T08:00"]
    np.testing.assert_array_equal(bars.time, np.array(times, dtype="datetime64[us]"))
    np.testing.assert_array_equal(bars.close, [2, 3])
    np.testing.assert_array_equal(bars.open, [1.5, np.nan])
    np.testing.assert_array_equal(bars.volume, [5, np.nan])


@pytest.mark.parametrize(
    "value",
    [
        "2024-01-02",
        "2024-01-02 00:00:00",
        "2024-01-02T00:00Z",
        "20240102",
        "1704153600",
        "1704153600000",
        "1704153600000000",
    ],
)
def test_reads_the_usual_ways_to_write_a_time(value: str) -> None:
    bars, _ = parse(rows("2024-01-01,1", f"{value},2"))
    assert bars.time[1] == np.datetime64("2024-01-02")


def test_limits_the_content_wherever_it_comes_from(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tables, "MAX_BYTES", 10)
    with pytest.raises(DataError, match="larger than 10"):
        parse(rows("2024-01-01,1", "2024-01-02,2"))


@pytest.mark.parametrize("header", ['date,close,"a;b;c;d"', 'date;close;"a,b,c"'])
def test_finds_the_separator_by_the_columns(header: str) -> None:
    separator = header[4]
    lines = [separator.join((f"2024-01-0{i}", str(i), "x")) for i in (1, 2)]
    bars, _ = parse(rows(*lines, header=header))
    np.testing.assert_array_equal(bars.close, [1, 2])


def test_refuses_moves_that_no_price_makes() -> None:
    assert problems(rows("2024-01-01,1", "2024-01-02,1001", "2024-01-03,1")) == [
        "line 3: the close is more than 1000 times the one before, or less than that part",
        "line 4: the close is more than 1000 times the one before, or less than that part",
    ]


def test_names_every_problem_with_its_line() -> None:
    content = rows(
        "2024-01-01,1",
        "2024-01-02,nan",
        "2024-01-03",
        "yesterday,3",
        "2024-01-05,1_000",
        "",
        "2024-01-06,",
        "2024-01-07,1e999",
    )
    assert problems(content) == [
        "line 3: the close 'nan' is not a number",
        "line 4: 1 values, but the header has 2",
        "line 5: the time 'yesterday' is not like 2026-01-31 or 2026-01-31T12:00",
        "line 6: the close '1_000' is not a number",
        "line 8: the close '' is not a number",
        "line 9: the close '1e999' is too large",
    ]


def test_names_prices_that_cannot_be() -> None:
    header = "date,open,high,low,close,volume"
    content = rows(
        "2024-01-01,1,2,1,2,0",
        "2024-01-02,1,2,1,-2,0",
        "2024-01-03,1,2,1,3,0",
        "2024-01-04,1,2,1,1,-1",
        header=header,
    )
    assert problems(content) == [
        "line 3: the close is not a price from 1e-100 to 1e+100",
        "line 5: the volume is not a number from 0 to 1e+100",
        "line 3: open or close is not between low and high",
        "line 4: open or close is not between low and high",
    ]


def test_leaves_out_repeated_lines_and_says_so() -> None:
    bars, findings = parse(rows("2024-01-01,1", "2024-01-02,2", "2024-01-02,2", "2024-01-03,3"))
    np.testing.assert_array_equal(bars.close, [1, 2, 3])
    assert [finding.kind for finding in findings] == [FindingKind.DUPLICATE]
    assert findings[0].detail == "line 4 repeats line 3 and was left out"
    assert findings[0].time == datetime(2024, 1, 2, tzinfo=UTC)


def test_refuses_two_prices_for_one_time_and_a_wrong_order() -> None:
    assert problems(rows("2024-01-01,1", "2024-01-01,2", "2024-01-03,3")) == [
        "line 3: other prices for the same time as line 2"
    ]
    assert problems(rows("2024-01-01,1", "2024-01-03,2", "2024-01-02,2", "2024-01-04,3")) == [
        "line 4: not in the order of time, compare line 3"
    ]


def test_turns_a_file_round_that_starts_with_the_newest_bar() -> None:
    bars, findings = parse(rows("2024-01-03,3", "2024-01-02,2", "2024-01-01,1"))
    np.testing.assert_array_equal(bars.close, [1, 2, 3])
    assert [finding.kind for finding in findings] == [FindingKind.REVERSED]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "line 1: the header has no column time and no close"),
        (b"date,price\n2024-01-01,1", "line 1: the header has no column close"),
        (b"date,time,close\n", "line 1: two columns are called time"),
        (b"date,close\n2024-01-01,1", "line 1: at least two rows with prices are needed"),
        (b"date,close\n2024-01-01,\xff", "line 2: this is not UTF-8 text"),
        (b'date,close\n"2024-01-01,1\n2024-01-02,2', "line 3: broken CSV"),
        (b"date,close\n" + b"1" * 5000, "line 2: longer than 4000 characters"),
        (b"a," * 70 + b"b\n", "line 1: more than 64 columns"),
    ],
)
def test_explains_files_that_are_no_prices(content: bytes, message: str) -> None:
    assert problems(content)[0].startswith(message)


def test_limits_the_list_of_problems_and_their_length() -> None:
    found = problems(rows(*["\x1b[31m" + "x" * 500 + ",1"] * 30))
    assert len(found) == 21
    assert found[-1] == "... and 10 more"
    assert max(map(len, found)) < 120
    assert "\x1b" not in "".join(found)


def test_limits_size_and_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = tmp_path / "prices.csv"
    file.write_bytes(rows("2024-01-01,1", "2024-01-02,2", "2024-01-03,3"))
    monkeypatch.setattr(tables, "MAX_BARS", 2)
    with pytest.raises(TableError, match="line 4: there are more than 2 rows"):
        read_csv(file)
    monkeypatch.setattr(tables, "MAX_BYTES", 10)
    with pytest.raises(DataError, match="larger than 10"):
        read_csv(file)


@settings(max_examples=300, deadline=None)
@given(
    st.one_of(
        st.binary(max_size=300),
        st.text(alphabet='0123456789-,;.":T\n\r eE', max_size=300).map(
            lambda text: f"date,close\n{text}".encode()
        ),
    )
)
@example(b"\r\x00")
def test_any_content_gives_bars_or_an_explanation(content: bytes) -> None:
    with contextlib.suppress(DataError):
        bars, _ = parse(content)
        assert isinstance(bars, Bars)


def test_reads_a_file_and_counts_its_bars_per_year(tmp_path: Path) -> None:
    days = np.arange("2020-01-01", "2024-01-01", dtype="datetime64[D]")
    days = days[np.is_busday(days)]
    file = tmp_path / "mine.csv"
    file.write_bytes(rows(*(f"{day},{100 + i % 7}" for i, day in enumerate(days))))
    market = read_csv(file)
    assert market.name == "mine"
    assert market.bars_per_year == pytest.approx(261, abs=0.5)
    assert not market.origin.synthetic
    assert market.truth is None
    assert market.findings == ()


def test_lists_missing_bars_and_jumps() -> None:
    hours = np.datetime64("2024-01-01", "us") + np.array([0, 1, 2, 5, 6]) * np.timedelta64(1, "h")
    bars = Bars.from_closes(hours, np.array([100, 101, 100, 101, 300.0]))
    findings = inspect(bars, Calendar.CONTINUOUS)
    assert [finding.kind for finding in findings] == [
        FindingKind.MISSING_BARS,
        FindingKind.PRICE_JUMP,
    ]
    assert findings[0].time == datetime(2024, 1, 1, 2, tzinfo=UTC)
    assert findings[0].detail == "the next bar is 3 steps later"
    assert findings[1].time == datetime(2024, 1, 1, 6, tzinfo=UTC)


def test_a_weekend_is_no_gap_in_prices_of_workdays_but_a_week_is() -> None:
    days = np.array(["2024-01-04", "2024-01-05", "2024-01-08", "2024-01-09", "2024-01-16"])
    bars = Bars.from_closes(days.astype("datetime64[us]"), np.array([1.0, 1.01, 1, 1.01, 1]))
    assert guess_calendar(bars) is Calendar.WORKDAYS
    assert [finding.kind for finding in inspect(bars, Calendar.WORKDAYS)] == [
        FindingKind.MISSING_BARS
    ]


def test_a_missing_weekday_is_listed() -> None:
    _, findings = parse(rows("2024-01-01,1", "2024-01-02,2"))
    assert findings == []
    days = np.array(["2024-01-01", "2024-01-02", "2024-01-04", "2024-01-05", "2024-01-09"])
    bars = Bars.from_closes(days.astype("datetime64[us]"), np.array([1.0, 1.01, 1, 1.01, 1]))
    found = inspect(bars, guess_calendar(bars))
    assert [(finding.kind, finding.time.day) for finding in found] == [
        (FindingKind.MISSING_DAYS, 2),
        (FindingKind.MISSING_DAYS, 5),
    ]
    assert found[0].detail == "1 weekdays without a bar follow; they may be holidays"


def test_steps_of_one_day_with_weekends_are_continuous() -> None:
    assert guess_calendar(from_closes(*range(1, 10)).bars) is Calendar.CONTINUOUS


def test_knows_times_before_1970() -> None:
    assert moment(np.datetime64("1926-07-01T12:00:00.5")) == datetime(
        1926, 7, 1, 12, 0, 0, 500_000, tzinfo=UTC
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"close": [1.0, 0.0, 1.0]}, "Bar 1: the close"),
        ({"close": [1.0, 1.0]}, "column close"),
        ({"time": ["2024-01-01", "2024-01-01", "2024-01-02"]}, "Bar 1 is not later"),
        ({"time": ["2024-01-01", "NaT", "2024-01-02"]}, "Bar 1 has no time"),
        ({"close": [1.0, 1.0, 1e-4]}, "Bar 2: the close is more than 1000"),
        ({"close": [1.0, 1.0, 1e101]}, "Bar 2: the close is not a price"),
        ({"volume": [1.0, np.inf, 1.0]}, "Bar 1: the volume"),
        ({"high": [9.0, 9.0, 0.5]}, "Bar 2: open or close"),
        ({"open": [9.0, np.inf, 1.0]}, "Bar 1: the open"),
    ],
)
def test_bars_cannot_hold_wrong_values(change: dict[str, list[object]], message: str) -> None:
    unknown = np.full(3, np.nan)
    columns = {
        "time": np.array(["2024-01-01", "2024-01-02", "2024-01-03"], dtype="datetime64[us]"),
        "close": np.ones(3),
    } | dict.fromkeys(("open", "high", "low", "volume"), unknown)
    kinds = {"time": "datetime64[us]"}
    columns |= {name: np.array(v, dtype=kinds.get(name, "f8")) for name, v in change.items()}
    with pytest.raises(DataError, match=message):
        Bars(**columns)
