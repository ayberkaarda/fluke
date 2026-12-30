import dataclasses
import re
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from fluke.cli import STUDIES, _raced, app
from fluke.data.bars import Bars
from fluke.data.synthetic import Weather, World, market
from fluke.engine import CostModel
from fluke.race import Race, race
from tests.worlds import COSTS


def test_the_winner_goes_back_into_the_crowd() -> None:
    old, new = [], []
    for seed in range(8):
        made = market(World(weather=Weather.CLUSTERS, bars=901, seed=seed))
        result = race(made, 100, 300, COSTS, seed)
        assert result.old.place == 1
        assert result.old.winner is not None
        assert result.old.best is not None
        assert result.old.middle is not None
        assert result.new.place is not None
        assert result.old.winner == result.old.best > result.old.middle
        assert (result.old.bars, result.new.bars) == (601, 300)
        final = result.verdict.steps[-1].after
        assert final is not None
        # The verdict asked the winner bar by bar, the race computed all bars at once.
        assert final.value == pytest.approx(result.new.winner, abs=1e-9)
        old.append(result.old.winner)
        new.append(result.new.place)
    assert min(old) > 0
    # Places of a coin are spread evenly from 1 to 100. Their mean has a deviation of 10.
    assert 20 < np.mean(new) < 81


def test_the_same_seed_gives_the_same_race() -> None:
    made = market(World(weather=Weather.CLUSTERS, bars=701, seed=1))
    # Only the time of the opening differs.
    first, second = (
        race(made, 20, 100, COSTS, 3).model_dump(exclude={"verdict": {"final_opened"}})
        for _ in range(2)
    )
    assert first == second


@pytest.mark.parametrize(
    ("rules", "new", "message"),
    [(1, 100, "at least 2 rules"), (20, 50, "final period"), (20, 800, "leave nothing")],
)
def test_refuses_a_race_that_says_nothing(rules: int, new: int, message: str) -> None:
    made = market(World(weather=Weather.CLUSTERS, bars=701, seed=1))
    with pytest.raises(ValueError, match=message):
        race(made, rules, new, COSTS, 0)


def test_a_race_without_costs_is_refused() -> None:
    made = market(World(weather=Weather.CLUSTERS, bars=701, seed=1))
    with pytest.raises(ValueError, match="without costs"):
        race(made, 20, 100, CostModel.none(), 0)


def test_who_earns_nothing_has_no_place() -> None:
    made = market(World(weather=Weather.CLUSTERS, bars=701, seed=1))
    # Without moves there is no slippage, so nothing is earned and nothing is paid.
    close = np.concatenate([made.bars.close[:560], np.full(141, made.bars.close[559])])
    flat = dataclasses.replace(made, bars=Bars.from_closes(made.bars.time, close), truth=None)
    result = race(flat, 20, 100, CostModel(fee=0, spread=0, slippage=0.1), 0)
    assert result.old.place == 1
    assert result.old.ranked == 20
    new = result.new
    assert (new.winner, new.place, new.ranked, new.best, new.middle) == (None, None, 0, None, None)
    assert Race.model_validate_json(result.model_dump_json()) == result
    told = _raced(result)
    assert "it has no ratio there" in told
    assert "nan" not in told


def test_the_command_tells_the_race() -> None:
    told = CliRunner().invoke(app, ["race", "--rules", "20"])
    assert told.exit_code == 0, told.output
    assert "20 rules toss a coin" in told.output
    assert re.search(r"new data, 250 bars +-?[0-9.]+ +[0-9]+ ", told.output)
    given = CliRunner().invoke(app, ["race", "--rules", "20", "--json"])
    assert Race.model_validate_json(given.output).rules == 20
    failed = CliRunner().invoke(app, ["race", "--rules", "20", "--new", "50"])
    assert failed.exit_code == 1
    assert "Error: " in failed.output


def test_studies_are_listed_and_run() -> None:
    listed = CliRunner().invoke(app, ["study"])
    assert all(name in listed.output for name in STUDIES)
    root = Path(__file__).parents[1]
    assert all((root / "studies" / f"{n.replace('-', '_')}.py").is_file() for n in STUDIES)
    unknown = CliRunner().invoke(app, ["study", "../error-rates"])
    assert unknown.exit_code == 1
    assert "There is no study" in unknown.output


def test_a_study_gets_its_own_options(capsys: pytest.CaptureFixture[str]) -> None:
    done = CliRunner().invoke(app, ["study", "error-rates", "--show"])
    assert done.exit_code == 0, done.output
    assert "Verdict against luck" in done.output + capsys.readouterr().out
    refused = CliRunner().invoke(app, ["study", "industries", "--runs", "3"])
    assert refused.exit_code == 2
