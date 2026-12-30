"""The files that this package writes for the lab must be the ones that it would write now."""

import json
import math
import os
from typing import cast

import pytest
from pydantic import BaseModel

from fluke.data.synthetic import Weather, World, market
from fluke.honesty.verdict import NoVerdict, Reason
from fluke.report import Answers, Coverage, Forecast, Report, Rise, report
from studies import golden, lab_tables, lab_types

TOLERANCE = 1e-9
"""Logarithms and powers differ in the last digits between computers. The lab is compared with the
files, and with a smaller tolerance."""


def difference(expected: object, found: object, place: str = "") -> str | None:
    """The first place where two answers are not the same, or None."""
    if isinstance(expected, dict) and isinstance(found, dict):
        if expected.keys() != found.keys():
            return f"{place}: other names"
        pairs = [(f"{place}.{key}", expected[key], found[key]) for key in expected]
    elif isinstance(expected, list) and isinstance(found, list):
        if len(expected) != len(found):
            return f"{place}: another length"
        pairs = [
            (f"{place}[{i}]", *pair) for i, pair in enumerate(zip(expected, found, strict=True))
        ]
    elif isinstance(expected, float) and isinstance(found, float):
        same = math.isclose(expected, found, rel_tol=TOLERANCE, abs_tol=1e-12)
        return None if same else f"{place}: {expected} and {found}"
    else:
        return None if expected == found else f"{place}: {expected} and {found}"
    return next((found for pair in pairs if (found := difference(pair[1], pair[2], pair[0]))), None)


def kept(name: str) -> list[object]:
    """What a golden file says."""
    text = (golden.FOLDER / f"{name}.json").read_text(encoding="utf-8")
    return cast("list[object]", json.loads(text))


@pytest.mark.parametrize("name", sorted(golden.FILES.keys() - {"random-studies"}))
def test_the_golden_vectors_are_what_the_package_says(name: str) -> None:
    assert difference(kept(name), json.loads(golden.code(name))) is None


def test_the_random_studies_are_what_the_package_says() -> None:
    """The first ones, as all take minutes: `just golden` makes them all."""
    count = golden.RANDOM if os.environ.get("FLUKE_GOLDEN") == "all" else 8
    given = kept("random-studies")
    assert len(given) == golden.RANDOM
    found = json.loads(json.dumps(golden.plain(golden.random_studies(count))))
    assert difference(given[:count], found) is None


def test_a_difference_is_noticed() -> None:
    assert difference({"a": [1.0, 2]}, {"a": [1.0 + 1e-12, 2]}) is None
    for other in ({"a": [1.0 + 1e-6, 2]}, {"a": [1.0, 3]}, {"a": [1.0]}, {"b": [1.0, 2]}, {}):
        assert difference({"a": [1.0, 2]}, other) is not None


def test_there_are_no_other_golden_files() -> None:
    assert {file.stem for file in golden.FOLDER.iterdir()} == set(golden.FILES)


def test_the_types_of_the_lab_are_made_from_the_present_classes() -> None:
    assert lab_types.FILE.read_text(encoding="utf-8") == lab_types.types()


def test_the_table_of_the_normal_distribution_is_the_one_of_numpy() -> None:
    assert lab_tables.FILE.read_text(encoding="utf-8") == lab_tables.code()


def test_a_report_says_what_is_needed_to_repeat_it_and_shows_no_price() -> None:
    prices = market(World(weather=Weather.RANDOM_WALK, bars=600, seed=1))
    verdict = NoVerdict(reason=Reason.NO_COSTS, detail="every trade was free")
    written = report(prices, verdict, seed=3)
    assert Report.model_validate_json(written.model_dump_json()) == written
    assert (written.market.bars, written.seed, written.market.synthetic) == (600, 3, True)
    assert str(float(prices.bars.close[-1])) not in written.model_dump_json()


def test_a_forecast_with_a_range_the_wrong_way_round_is_refused() -> None:
    period = {
        "result": 0.01,
        "ranges": [{"promised": 0.9, "low": 0.1, "high": -0.1}],
        "rise": {"low": 0.4, "high": 0.6},
        "opinion": "none",
    }
    forecast = {
        "unit": "week",
        "first": 1,
        "periods": [period],
        "coverage": [],
        "abstention": [],
        "always_up": {"answered": 1, "right": 1},
        "opinions": {"answered": 0, "right": 0},
        "learned": 0,
        "commit": "0",
        "seed": 0,
    }
    with pytest.raises(ValueError, match="above the high one"):
        Forecast.model_validate(forecast)
    period["ranges"] = [{"promised": 0.9, "low": -0.1, "high": 0.1}]
    assert Forecast.model_validate(forecast).version == 1


@pytest.mark.parametrize(
    ("part", "values"),
    [
        (Rise, {"low": 0.9, "high": 0.1}),
        (Answers, {"answered": 1, "right": 5}),
        (Coverage, {"regime": "all", "promised": 0.9, "kept": 90, "periods": 10}),
    ],
)
def test_a_forecast_that_contradicts_itself_is_refused(
    part: type[BaseModel], values: dict[str, object]
) -> None:
    with pytest.raises(ValueError, match=r"than|above"):
        part.model_validate(values)


@pytest.mark.parametrize("limit", [{"exclusiveMinimum": 0}, {"maxLength": 3}, {"format": "uri"}])
def test_a_limit_that_the_lab_would_not_check_is_an_error(limit: dict[str, object]) -> None:
    with pytest.raises(ValueError, match="There is no rule for"):
        lab_types.code({"type": "string", **limit})
