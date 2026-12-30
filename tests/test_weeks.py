"""The plain data for the page about one market."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from fluke.data.synthetic import Weather, World
from fluke.engine import CostModel
from fluke.honesty.ledger import Ledger
from fluke.models.weeks import WeeksReport, forecast_weeks, page_data

WORLD = World(weather=Weather.REGIMES, bars=901, seed=16, volatility=0.02, bars_per_year=52)


@pytest.fixture(scope="module")
def report(tmp_path_factory: pytest.TempPathFactory) -> WeeksReport:
    ledger = Ledger.new(Path(tmp_path_factory.mktemp("weeks")) / "ledger")
    return forecast_weeks(WORLD, CostModel(fee=0.0002, spread=0.0002, slippage=0.05), ledger)


def test_the_page_gets_these_fields_and_no_others(report: WeeksReport) -> None:
    found = json.loads(json.dumps(page_data(report, "abc"), allow_nan=False))
    names = "version unit first periods coverage abstention always_up opinions learned commit seed"
    assert list(found) == names.split()
    assert (found["version"], found["unit"], found["commit"], found["seed"]) == (
        1,
        "week",
        "abc",
        16,
    )
    assert (found["learned"], found["first"], len(found["periods"])) == (700, 141, 60)
    # The last shown week is the last one of the 200 that count.
    assert found["first"] + len(found["periods"]) - 1 == found["always_up"]["answered"] == 200
    assert found["abstention"][0]["answered"] == 200
    assert found["opinions"] in found["abstention"]
    assert len(found["coverage"]) == 16
    for period, week in zip(found["periods"], report.weeks[-60:], strict=True):
        assert set(period) == {"result", "ranges", "rise", "opinion"}
        assert period["result"] == week.result
        assert [one["promised"] for one in period["ranges"]] == [0.95, 0.9, 0.8, 0.5]
        assert [one["high"] for one in period["ranges"]] == list(week.reach)[::-1]
        assert all(one["low"] == -one["high"] for one in period["ranges"])
        assert 0 <= period["rise"]["low"] <= period["rise"]["high"] <= 1


def test_what_cannot_be_shown_is_refused(report: WeeksReport) -> None:
    for shown in (0, 201):
        with pytest.raises(ValueError, match="cannot be shown"):
            page_data(report, "abc", shown)
    empty = replace(report.weeks[-1], reach=(-0.1, 0.1, 0.2, 0.3))
    with pytest.raises(ValueError, match="holds nothing"):
        page_data(replace(report, weeks=(*report.weeks[:-1], empty)), "abc")
