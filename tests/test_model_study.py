"""A small version of the study of the models. The full one is run on demand."""

import dataclasses
import json
import math
import tomllib
from typing import Any

import numpy as np
import pytest

from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.models.volatility import next_squares
from studies.ideal import expected_squares, storms
from studies.models import (
    DESIGN,
    RESULT,
    Cell,
    Mean,
    cells,
    columns,
    fits,
    mean,
    once,
    page,
    share,
    shown,
    together,
    with_fair_signs,
)

DESIGNED = tomllib.loads(DESIGN.read_text(encoding="utf-8"))
SEED = 7


@pytest.mark.parametrize("weather", list(Weather))
def test_nothing_forecasts_better_than_the_ideal(weather: Weather) -> None:
    """Neither a little more nor a little less than what the ideal says is better on average.

    The signal is so strong that it is a large part of the squares.
    """
    planted = PlantedSignal(kind=SignalKind.HIDDEN, bars=1, sharpe=20)
    world = World(weather=weather, bars=200_000, seed=3, signal=planted)
    made = market(world)
    ideal, came = expected_squares(world, made, 5), next_squares(made.bars, 5)
    judged = slice(1000, -5)
    ideal, came = ideal[judged], came[judged]
    # Of the outcomes as multiples of the forecast, the mean is 1, whatever the forecast was.
    ratio = came / ideal
    for chosen in (ideal <= np.median(ideal), ideal > np.quantile(ideal, 0.8)):
        if chosen.any():
            assert abs(ratio[chosen].mean() - 1) < 0.04, weather


def test_the_ideal_in_a_random_walk_is_known_exactly() -> None:
    """The numbers of the review: 0.0001 for the noise, and the square of 0.01 * 20 / sqrt(252)."""
    for sharpe, expected in ((None, 0.0001), (20, 0.0001 + 0.0001 * 400 / 252)):
        planted = None
        if sharpe is not None:
            planted = PlantedSignal(kind=SignalKind.HIDDEN, bars=1, sharpe=sharpe)
        world = World(weather=Weather.RANDOM_WALK, bars=300, seed=3, signal=planted)
        np.testing.assert_allclose(expected_squares(world, market(world), 5), expected, rtol=1e-12)


def test_the_states_are_those_of_the_market() -> None:
    world = World(weather=Weather.REGIMES, bars=20_000, seed=4)
    returns, state = market(world).bars.returns(), storms(world)[1:]
    assert 0.1 < state.mean() < 0.3
    assert returns[state == 1].std() / returns[state == 0].std() == pytest.approx(3, rel=0.05)


def test_a_mean_over_markets_has_the_interval_of_student() -> None:
    values = np.array([1.0, 2.0, 3.0, 6.0])
    found = mean(values)
    # By hand: a mean of 3, a deviation of sqrt(14 / 3), and 3.182446 for 3 degrees of freedom.
    reach = 3.182446305 * math.sqrt(14 / 3) / 2
    assert found.ends() == pytest.approx((3 - reach, 3 + reach))
    assert Mean(0.2, 0.01, 99).differs(0, 10) == 1
    assert Mean(-0.2, 0.01, 99).differs(0, 10) == -1
    assert Mean(0.02, 0.01, 99).differs(0, 10) == 0
    # With wholes of the same size a share is the mean of the shares.
    same = share(values, np.full(4, 10.0))
    assert (same.value, same.error) == pytest.approx((found.value / 10, found.error / 10))


def test_fixed_strata_add_no_error_of_their_own() -> None:
    """Four kinds of weather with other rates, but without any spread inside, are known exactly."""
    known = [mean(np.full(5, rate)) for rate in (0.2, 0.3, 0.5, 0.6)]
    assert together(known).value == pytest.approx(0.4)
    assert together(known).error == pytest.approx(0, abs=1e-12)
    # By hand: equal errors shrink by the root of their number, and the freedoms add up.
    same = together([Mean(rate, 0.02, 59) for rate in (0.2, 0.3, 0.5, 0.6)])
    assert (same.error, same.freedom) == pytest.approx((0.01, 4 * 59))


def test_matched_controls_come_from_one_market() -> None:
    chosen = [cell for cell in cells(DESIGNED) if cell.weather == "clusters"]
    numbers = {cell.edge.split()[0]: cell.seeds for cell in chosen}
    assert numbers["permuted"] == numbers["redrawn"] == numbers["signs"]
    every = [cell.seeds for cell in cells(DESIGNED)]
    assert len(set(every)) == len(every) - 2 * 4
    source = market(World(weather=Weather.CLUSTERS, bars=2000, seed=1))
    signed = with_fair_signs(source, 2).bars.returns()
    np.testing.assert_allclose(np.sort(np.abs(signed)), np.sort(np.abs(source.bars.returns())))
    assert abs((signed > 0).mean() - 0.5) < 0.05


def test_a_small_study_can_be_shown() -> None:
    """Every edge and both kinds of cells, with two markets each."""
    chosen = [cell for cell in cells(DESIGNED) if cell.weather == "regimes"]
    assert len(chosen) == 11
    table: list[dict[str, Any]] = []
    for cell in chosen:
        if cell.edge not in ("none", "signs 20 3.0", "momentum 20 3.0"):
            continue
        rows = [once(cell, SEED, run) for run in range(2)]
        assert fits((cell, SEED, 0, 2), json.loads(json.dumps(rows)))
        assert not fits((cell, SEED, 0, 3), rows)
        assert not fits((cell, SEED, 0, 2), [rows[0], {"run": 1}])
        assert not fits((cell, SEED, 0, 2), [rows[0], rows[1] | {"trees": math.nan}])
        table.append(
            {"part": cell.part, "weather": cell.weather, "edge": cell.edge, **columns(rows)}
        )
    text = shown({"cells": table, "page": dataclasses.asdict(page(DESIGNED, SEED))})
    assert "calm state" in text
    assert "momentum 20 3.0" in text
    assert "1000" in text
    # 7 ways to answer and 2 models with 5 more thresholds. Two that always say the same are one.
    trials = table[1]["values"]["trials"]
    assert all(12 <= count <= 17 for count in trials)


def test_the_same_seed_gives_the_same_market_and_the_same_row() -> None:
    cell = Cell("direction", "clusters", "permuted 20 3.0", 1600, 0, (0.5,), 0.0002, 0.0002, 0.05)
    first, again, other = (once(cell, SEED, run) for run in (0, 0, 1))
    assert first == again
    assert first != other


@pytest.mark.skipif(not RESULT.exists(), reason="the study has not been run yet")
def test_the_published_result_belongs_to_the_design() -> None:
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    assert result["base"] == DESIGNED["main_base"]
    assert not result["origin"]["modified"]
    assert [row["runs"] for row in result["cells"]] == [
        DESIGNED[cell.part]["runs"] for cell in cells(DESIGNED)
    ]
    assert len(shown(result)) > 1000
