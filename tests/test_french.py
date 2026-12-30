"""The library's data must not be passed on, so these files are made up in its format."""

import io
import zipfile
from datetime import UTC, datetime

import httpx
import numpy as np
import pytest

from fluke.data import french
from fluke.data.bars import DataError, FindingKind, Origin
from fluke.data.french import address, download, read

NOW = datetime(2024, 5, 1, tzinfo=UTC)
ORIGIN = Origin(source="test")
NAMES = ("Aaaaa", "Bbbbb", "Ccccc", "Ddddd", "Eeeee")


def content(*rows: str, names: tuple[str, ...] = NAMES, title: str = french.SECTION) -> str:
    head = ["This file was made up.", "", f"  {title}", "," + ",".join(names)]
    tail = [
        "",
        "",
        "  Average Equal Weighted Returns -- Daily",
        ",X",
        "20240102,   9.99",
        "",
        "End",
    ]
    return "\r\n".join([*head, *rows, *tail])


DAYS = (
    "20240102,   1.00,  -2.00,   0.00,   0.50, -99.99",
    "20240103,  10.00,  -1.00,   0.10,  -0.50,   1.00",
    "20240104, -10.00,   3.00,  -0.10,   0.25,   2.00",
    "20240105,   5.00,   0.00,   0.00,   0.00,   3.00",
)


def archive(text: str, name: str = "5_Industry_Portfolios_Daily.csv") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr(name, text)
    return buffer.getvalue()


def server(body: bytes, status: int = 200) -> httpx.MockTransport:
    return httpx.MockTransport(lambda _: httpx.Response(status, content=body))


def test_downloads_one_market_for_each_industry() -> None:
    asked: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(200, content=archive(content(*DAYS)))

    markets = download(5, NOW, httpx.MockTransport(answer))
    assert [str(request.url) for request in asked] == [address(5)]
    assert not {"cookie", "authorization", "from", "referer"} & set(asked[0].headers)
    assert "fluke" not in asked[0].headers["user-agent"].lower()
    assert [market.name for market in markets] == [f"french-5-{name}" for name in NAMES]
    first = markets[0]
    np.testing.assert_allclose(first.bars.close, [101, 111.1, 99.99, 104.9895])
    np.testing.assert_allclose(first.bars.returns(), [0.1, -0.1, 0.05])
    assert first.bars.time[0] == np.datetime64("2024-01-02")
    assert np.isnan(first.bars.open).all()
    assert first.origin.downloaded == NOW
    assert first.origin.address == address(5)
    assert not first.origin.synthetic


def test_starts_after_the_last_missing_return_and_says_so() -> None:
    market = read(content(*DAYS), ORIGIN)[4]
    assert len(market.bars) == 3
    assert market.findings[0].kind is FindingKind.MISSING_VALUE
    assert market.findings[0].detail.startswith("1 returns are missing")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (content(*DAYS, title="Something else"), "exactly one part"),
        (content(*DAYS, "20240230, 1.00, 1.00, 1.00, 1.00, 1.00"), "Line 9 has a day"),
        (content(*DAYS, "20240108, 1.00, 1.00"), "Line 9 is not a day with 5"),
        (content(*DAYS, "20240108, 1.00, 1.00, nan, 1.00, 1.00"), "Line 9 has a return"),
        (content(*DAYS, "202401, 1.00, 1.00, 1.00, 1.00, 1.00"), "Line 9 is not a day"),
        (content(*DAYS, "20240108, 1.00, 1.00, 1.00, 1.00, -100.00"), "Eeeee"),
        (content(*DAYS, DAYS[0]), "not later"),
        (content(*DAYS, names=("A", "A", "B", "C", "D")), "names of industries"),
        (content(*DAYS, names=("A", "../x", "B", "C", "D")), "names of industries"),
        (content(), "no returns"),
    ],
)
def test_refuses_a_file_in_another_format(text: str, message: str) -> None:
    with pytest.raises(DataError, match=message):
        read(text, ORIGIN)


def test_refuses_answers_that_are_not_the_file(monkeypatch: pytest.MonkeyPatch) -> None:
    good = archive(content(*DAYS))
    two = io.BytesIO(good)
    with zipfile.ZipFile(two, "a") as file:
        file.writestr("more.csv", "")
    for body, status, message in (
        (b"", 404, "answered 404"),
        (b"", 302, "answered 302"),
        (b"<html>", 200, "not a readable ZIP"),
        (good[:-30], 200, "not a readable ZIP"),
        (good[:80] + b"\xff" * 20 + good[100:], 200, "not a readable ZIP"),
        (two.getvalue(), 200, "exactly one CSV"),
        (archive("x", "run.exe"), 200, "exactly one CSV"),
        (archive("é"), 200, "characters"),
        (archive(content(*DAYS, names=NAMES)), 200, None),
    ):
        if message is None:
            assert len(download(5, NOW, server(body, status))) == 5
            continue
        with pytest.raises(DataError, match=message):
            download(5, NOW, server(body, status))
    with pytest.raises(DataError, match="5 industries and not 10"):
        download(10, NOW, server(good))
    monkeypatch.setattr(french, "MAX_CONTENT", 50)
    with pytest.raises(DataError, match="unpacked file is larger"):
        download(5, NOW, server(good))
    monkeypatch.setattr(french, "MAX_DOWNLOAD", 50)
    with pytest.raises(DataError, match="larger than 50"):
        download(5, NOW, server(good))


def test_reports_a_failed_connection() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    with pytest.raises(DataError, match="no network"):
        download(5, NOW, httpx.MockTransport(fail))


def test_knows_which_files_exist() -> None:
    with pytest.raises(ValueError, match="5, 10, 12"):
        address(11)
