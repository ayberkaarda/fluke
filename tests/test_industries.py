import dataclasses
import json
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fluke import provenance
from fluke.compiled import Floats
from fluke.data import store
from fluke.data.bars import Bars, Market
from fluke.honesty.ledger import Ledger
from studies import industries
from studies.industries import REAL, WORLDS, Task, fits, job, made_up, part_of, shuffled, study

SMALL = """
development_base = 1
main_base = 2
checksum = "none"
industries = 3
worlds = 2
block = 5
[costs]
fee = 0.0005
spread = 0.0005
slippage = 0.05
[parts.only]
start = 2000-01-01
final = 2002-01-01
end = 2002-07-01
[families]
momentum = [1, 2, 3, 5, 10, 20, 40, 60, 120, 250]
breakouts = [5, 20]
crossings = [[1, 20], [5, 50]]
band-reversal = [[10, 1.0], [20, 2.0]]
"""


@pytest.fixture
def small(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    file = tmp_path / "small.toml"
    file.write_text(SMALL, encoding="utf-8")
    monkeypatch.setattr(industries, "DESIGN", file)
    design: dict[str, Any] = tomllib.loads(SMALL)
    made_up(tmp_path, 1, design)
    return design


def real_task(folder: Path) -> Task:
    panel = industries.panel_key(industries._load(folder, 3))
    return Task(str(folder), "only", REAL, 1, panel)


def cut(folder: Path, design: dict[str, Any]) -> tuple[list[Market], int]:
    parts = [part_of(m, design["parts"]["only"]) for m in industries._load(folder, 3)]
    return [market for market, _ in parts], parts[0][1]


def test_the_search_ends_before_the_final_period(tmp_path: Path, small: dict[str, Any]) -> None:
    [first, *_], known = cut(tmp_path, small)
    limit = np.datetime64("2002-01-01")
    assert first.bars.time[known - 1] < limit <= first.bars.time[known]
    assert first.bars.time[-1] < np.datetime64("2002-07-01")


@pytest.mark.parametrize("kind", WORLDS)
def test_a_world_keeps_the_days_together(tmp_path: Path, small: dict[str, Any], kind: str) -> None:
    markets, known = cut(tmp_path, small)
    before = np.stack([m.bars.returns() for m in markets], axis=1)
    after = np.stack([shuffled(m, known, kind, (5, 6), 5).bars.returns() for m in markets], axis=1)
    assert not np.allclose(before, after)
    # Each day of a world is a day of all three portfolios, from the same period.
    for part in (slice(None, known - 1), slice(known - 1, None)):
        old, new = before[part], after[part]
        places = np.abs(new[:, None, :] - old[None, :, :]).max(axis=2)
        assert places.min(axis=1).max() < 1e-12
        if kind == "permutation":
            assert sorted(places.argmin(axis=1)) == list(range(len(old)))


def test_the_real_data_open_their_final_period_once(tmp_path: Path, small: dict[str, Any]) -> None:
    task = real_task(tmp_path)
    [found] = job(task)
    assert fits(task, [found])
    assert not fits(task, [{**found, "winner": {}}])
    assert len(found["cells"]) == 12
    ledger = Ledger(industries.ledger_path(tmp_path, "only"))
    assert len(ledger.openings) == 1
    # The winner is the best of all cells, and every cell knew of all trials.
    assert found["winner"]["net"] == max(cell["net"] for cell in found["cells"])
    assert found["winner"]["net"] == pytest.approx(max(found["families"].values()))
    assert {cell["trials"] for cell in found["cells"]} == {ledger.trials()} == {48}
    assert not any({"new_data", "conclusion"} & set(cell) for cell in found["cells"])
    assert found["winner"]["final"] is not None
    assert small["industries"] == 3


def test_a_run_that_was_stopped_after_the_opening_gives_the_same(
    tmp_path: Path, small: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def stop(*_: object) -> Floats:
        raise KeyboardInterrupt

    task = real_task(tmp_path)
    [undisturbed] = job(task)
    path = industries.ledger_path(tmp_path, "only")
    path.unlink()
    with monkeypatch.context() as patch:
        patch.setattr("fluke.honesty.final.net_returns", stop)
        with pytest.raises(KeyboardInterrupt):
            job(task)
    assert len(Ledger(path).openings) == 1
    assert job(task) == [undisturbed]
    assert len(Ledger(path).openings) == 1
    # Also if it was stopped after the outcome, but before the result was kept.
    assert job(task) == [undisturbed]
    assert small["industries"] == 3


def test_other_bars_are_another_study(tmp_path: Path, small: dict[str, Any]) -> None:
    task = real_task(tmp_path)
    first = industries._load(tmp_path, 3)[0]
    close = first.bars.close.copy()
    close[7] *= 1.001
    changed = dataclasses.replace(first, bars=Bars.from_closes(first.bars.time, close))
    store.save(changed, tmp_path / f"{first.name}.parquet")
    assert changed.origin.checksum == first.origin.checksum
    assert real_task(tmp_path).panel != task.panel
    with pytest.raises(SystemExit, match="were changed"):
        job(task)
    # One day less in one portfolio would shift its days against the others.
    store.save(dataclasses.replace(first, bars=first.bars[1:]), tmp_path / f"{first.name}.parquet")
    with pytest.raises(SystemExit, match="same days"):
        real_task(tmp_path)
    assert small["industries"] == 3


def test_a_small_study_can_be_shown_and_holds_no_returns(
    tmp_path: Path, small: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def here(
        work: Callable[[Task], object],
        jobs: list[tuple[str, Task]],
        *_: object,
        fits: Callable[[Task, object], bool],
    ) -> dict[str, object]:
        """Other processes would read the real design."""
        done = {name: work(task) for name, task in jobs}
        assert all(fits(task, done[name]) for name, task in jobs)
        return done

    monkeypatch.setattr(industries, "run_all", here)
    result = study(development=True, workers=1, worlds=2, folder=tmp_path)
    text = industries.shown(json.loads(json.dumps(result)))
    assert "### only" in text
    assert "permutation, 2 worlds" in text

    def longest(value: object) -> int:
        """The longest row of numbers anywhere in the result."""
        if isinstance(value, dict):
            return max(map(longest, value.values()), default=0)
        if isinstance(value, list):
            numbers = sum(isinstance(item, int | float) for item in value)
            return max(numbers, *map(longest, value)) if value else 0
        return 0

    assert longest(result) == len(industries.POINTS)
    assert small["worlds"] == 2


def test_the_main_run_needs_the_data_of_the_design(
    tmp_path: Path, small: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    origin = provenance.collect().model_copy(update={"modified": False})
    monkeypatch.setattr(provenance, "collect", lambda: origin)
    with pytest.raises(SystemExit, match="changed its file"):
        study(development=False, workers=1, worlds=None, folder=tmp_path)
    with pytest.raises(SystemExit, match="0 of 3 portfolios"):
        study(development=False, workers=1, worlds=None, folder=tmp_path / "empty")
    assert small["checksum"] == "none"


def test_a_second_opening_is_refused(
    tmp_path: Path, small: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    origin = provenance.collect().model_copy(update={"modified": False})
    monkeypatch.setattr(provenance, "collect", lambda: origin)
    text = SMALL.replace('"none"', '"made up"')
    (tmp_path / "small.toml").write_text(text, encoding="utf-8")
    Ledger.new(industries.ledger_path(tmp_path, "only"))
    with pytest.raises(SystemExit, match="new only once"):
        study(development=False, workers=1, worlds=None, folder=tmp_path)
    assert small["worlds"] == 2
