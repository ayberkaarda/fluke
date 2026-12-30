"""A small version of the study of the error rates. The full one is run on demand."""

import json
import tomllib
from pathlib import Path

import pytest
from scipy import stats

from fluke.honesty.verdict import LEVEL
from studies import runner
from studies.error_rates import DESIGN, RESULT, Cell, cells, counted, interval, once
from studies.runner import run_all, running_game

DESIGNED = tomllib.loads(DESIGN.read_text(encoding="utf-8"))
SEED = 7


def rows(cell: Cell, number: int, runs: int) -> dict[str, int]:
    return counted([once(cell, SEED, number, run) for run in range(runs)])


def test_luck_is_rarely_taken_for_more() -> None:
    """All kinds of weather, 10 and 100 trials, with binomial bounds."""
    chosen = [
        cell for cell in cells(DESIGNED, "null") if cell.returns == 500 and cell.trials < 1000
    ]
    assert len(chosen) == 16
    found = [rows(cell, number, 25) for number, cell in enumerate(chosen)]
    runs = sum(row["runs"] for row in found)
    assert runs == 400
    for method in ("verdict", "deflated", "reality"):
        # More than this happens once in 10,000 times if the rate is exactly 5 %.
        most = stats.binom.ppf(1 - 1e-4, runs, LEVEL)
        assert sum(row[method] for row in found) <= most, method
    # Without counting the trials the same markets would give false alarms all the time.
    assert sum(row["trials_not_counted"] for row in found) > 0.4 * runs


def test_a_strong_edge_is_found() -> None:
    chosen = [
        cell
        for cell in cells(DESIGNED, "skill")
        if (cell.returns, cell.trials, cell.sharpe) == (2500, 10, 3.0)
    ]
    assert len(chosen) == 4
    found = [rows(cell, number, 10) for number, cell in enumerate(chosen)]
    assert sum(row["verdict"] for row in found) >= 34


def test_interval_against_known_values() -> None:
    """The rule of three: 0 of n gives an upper end of about 3.69 / n for two sides."""
    assert interval(0, 1000)[0] == 0
    assert interval(0, 1000)[1] == pytest.approx(3.69 / 1000, rel=0.01)
    low, high = interval(50, 1000)
    assert stats.binom.sf(49, 1000, low) == pytest.approx(0.025)
    assert stats.binom.cdf(50, 1000, high) == pytest.approx(0.025)
    assert interval(5, 5)[1] == 1


def test_the_published_result_belongs_to_the_design() -> None:
    if not RESULT.exists():
        pytest.skip("The main run has not been made yet")
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    assert result["base"] == DESIGNED["main_base"]
    assert not result["origin"]["modified"]
    parts = [cells(DESIGNED, part) for part in ("null", "skill")]
    assert len(result["cells"]) == sum(map(len, parts))
    for row in result["cells"]:
        assert row["runs"] == DESIGNED[row["part"]]["runs"]


def double(number: int) -> int:
    return 2 * number


def test_a_stopped_calculation_goes_on_where_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "_programs", lambda: [])
    for name in ("NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
        monkeypatch.setenv(name, "1")
    kept = tmp_path / "runs.jsonl"
    # One finished job with a value that shows it was not done again, and half a line.
    kept.write_text('["a", 100]\n["b", 1')
    jobs = [("a", 1), ("b", 2), ("c", 3)]
    assert run_all(double, jobs, kept, 2) == {"a": 100, "b": 4, "c": 6}
    assert len(kept.read_text().splitlines()) == 3
    assert run_all(double, jobs, kept, 2) == {"a": 100, "b": 4, "c": 6}


def test_knows_games_by_their_names(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "_programs", lambda: ["codec-service.exe", "vgc.exe", "python.exe"])
    assert running_game() is None
    monkeypatch.setenv("FLUKE_PAUSE_FOR", "chess, pyth")
    assert running_game() == "python.exe"
    monkeypatch.setattr(runner, "_programs", lambda: ["valorant-win64-shipping.exe"])
    assert running_game() == "valorant-win64-shipping.exe"
