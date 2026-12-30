from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from fluke.data.bars import DataError, Finding, FindingKind, Market, Origin
from fluke.data.nulls import permuted
from fluke.data.store import PlaceError, load, save
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from tests.worlds import from_closes

PLANTED = PlantedSignal(kind=SignalKind.HIDDEN, bars=5, sharpe=1.25)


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
    for prices in (real, permuted(real, 0)):
        with pytest.raises(PlaceError, match="Git repository"):
            save(prices, file)
    assert not file.parent.exists()
    save(market(World(weather=Weather.RANDOM_WALK, bars=10, seed=0)), file)


def test_explains_files_that_are_not_its_own(tmp_path: Path) -> None:
    file = tmp_path / "m.parquet"
    file.write_text("no")
    with pytest.raises(DataError, match="not a Parquet file"):
        load(file)
