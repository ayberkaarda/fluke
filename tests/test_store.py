from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from fluke.data.bars import DataError, Finding, FindingKind, Market, Origin
from fluke.data.nulls import permuted
from fluke.data.store import PlaceError, load, save
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from tests.worlds import from_closes

PLANTED = PlantedSignal(kind=SignalKind.PERIODS, bars=5, sharpe=1.25)


def test_a_market_comes_back_with_its_true_answer(tmp_path: Path) -> None:
    before = market(World(weather=Weather.REGIMES, bars=300, seed=1, signal=PLANTED))
    save(before, tmp_path / "new/market.parquet")
    after = load(tmp_path / "new/market.parquet")
    for name in ("time", "open", "high", "low", "close", "volume"):
        np.testing.assert_array_equal(getattr(after.bars, name), getattr(before.bars, name))
    assert (after.name, after.bars_per_year, after.origin) == (
        before.name,
        before.bars_per_year,
        before.origin,
    )
    assert after.truth is not None
    assert before.truth is not None
    assert after.truth.sharpe == 1.25
    assert after.truth.description == before.truth.description
    np.testing.assert_array_equal(after.truth.signal, before.truth.signal)
    assert [file.name for file in (tmp_path / "new").iterdir()] == ["market.parquet"]


def test_findings_and_origin_come_back(tmp_path: Path) -> None:
    time = datetime(2024, 1, 2, tzinfo=UTC)
    finding = Finding(kind=FindingKind.PRICE_JUMP, time=time, detail="large")
    plain = from_closes(1, 2, 3)
    origin = Origin(source="somewhere", checksum="ab", downloaded=time)
    save(Market("mine", plain.bars, 365.25, origin, (finding,)), tmp_path / "m.parquet")
    after = load(tmp_path / "m.parquet")
    assert after.findings == (finding,)
    assert after.origin == origin
    assert after.truth is None


def test_real_prices_never_get_into_a_repository(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    file = tmp_path / "deep/inside/m.parquet"
    real = from_closes(1, 2, 3)
    longer = from_closes(*(100 + i % 7 for i in range(101)))
    for prices in (real, permuted(longer, 0)):
        with pytest.raises(PlaceError, match="Git repository"):
            save(prices, file)
    assert not file.parent.exists()
    save(market(World(weather=Weather.RANDOM_WALK, bars=10, seed=0)), file)


def test_a_link_out_of_a_repository_does_not_help(tmp_path: Path) -> None:
    repository, outside = tmp_path / "repository", tmp_path / "outside"
    (repository / ".git").mkdir(parents=True)
    outside.mkdir()
    link = repository / "m.parquet"
    try:
        link.symlink_to(outside / "m.parquet")
        (outside / "back").symlink_to(repository, target_is_directory=True)
    except OSError:
        pytest.skip("This account may not make links")
    for path in (link, outside / "back/m.parquet"):
        with pytest.raises(PlaceError):
            save(from_closes(1, 2, 3), path)
    assert link.is_symlink()


def test_writes_only_its_own_file(tmp_path: Path) -> None:
    """A file with a likely name for unfinished work must stay what it is."""
    (tmp_path / "m.unfinished").write_text("mine")
    save(from_closes(1, 2, 3), tmp_path / "m.parquet")
    assert (tmp_path / "m.unfinished").read_text() == "mine"
    assert {file.name for file in tmp_path.iterdir()} == {"m.unfinished", "m.parquet"}


def test_explains_files_that_are_not_its_own(tmp_path: Path) -> None:
    file = tmp_path / "m.parquet"
    file.write_text("no")
    with pytest.raises(DataError, match="not a Parquet file"):
        load(file)
