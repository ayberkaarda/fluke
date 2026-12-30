"""A small version of the study of the models. The full one is run on demand."""

import json
import math
import tomllib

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
    share,
    shown,
)

DESIGNED = tomllib.loads(DESIGN.read_text(encoding="utf-8"))
SEED = 7


@pytest.mark.parametrize("weather", list(Weather))
def test_nothing_forecasts_better_than_the_ideal(weather: Weather) -> None:
    """Neither a little more nor a little less than what the ideal says is better on average."""
    planted = PlantedSignal(kind=SignalKind.HIDDEN, bars=1, sharpe=2)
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
    assert Mean(0.2, 0.01, 100).differs(0, 10) == 1
    assert Mean(-0.2, 0.01, 100).differs(0, 10) == -1
    assert Mean(0.02, 0.01, 100).differs(0, 10) == 0
    # With wholes of the same size a share is the mean of the shares.
    same = share(values, np.full(4, 10.0))
    assert (same.value, same.error) == pytest.approx((found.value / 10, found.error / 10))


def test_a_small_study_can_be_shown() -> None:
    """Every edge and both kinds of cells, with two markets each."""
    chosen = [cell for cell in cells(DESIGNED) if cell.weather == "regimes"]
    assert len(chosen) == 9
    table = []
    for number, cell in enumerate(chosen):
        if cell.edge not in ("none", "momentum 20 3.0"):
            continue
        rows = [once(cell, SEED, number, run) for run in range(2)]
        assert fits((cell, SEED, number, 0, 2), json.loads(json.dumps(rows)))
        assert not fits((cell, SEED, number, 0, 3), rows)
        assert not fits((cell, SEED, number, 0, 2), [rows[0], {"run": 1}])
        assert not fits((cell, SEED, number, 0, 2), [rows[0], rows[1] | {"trees": math.nan}])
        table.append(
            {"part": cell.part, "weather": cell.weather, "edge": cell.edge, **columns(rows)}
        )
    text = shown({"cells": table})
    assert "calm state" in text
    assert "momentum 20 3.0" in text


def test_the_same_seed_gives_the_same_market_and_the_same_row() -> None:
    cell = Cell("direction", "clusters", "permuted 20 3.0", 1600, (0.9,), 0.0002, 0.0002, 0.05)
    first, again, other = (once(cell, SEED, 0, run) for run in (0, 0, 1))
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
