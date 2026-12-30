"""Small markets for the tests, and the engine with one ledger for all of them."""

import atexit
import shutil
import tempfile
from functools import cache
from pathlib import Path

import numpy as np

from fluke.data.bars import Bars, Market, Origin
from fluke.engine import CostModel, Results, Strategy
from fluke.engine import backtest as real_backtest
from fluke.honesty.ledger import Ledger

COSTS = CostModel(fee=0.001, spread=0.0004, slippage=0.2)
FREE = CostModel.none()


def from_closes(*close: float, bars_per_year: float = 252.0) -> Market:
    time = np.datetime64("2020-01-01", "us") + np.arange(len(close)) * np.timedelta64(1, "D")
    return Market(
        "made-up", Bars.from_closes(time, np.array(close)), bars_per_year, Origin(source="test")
    )


@cache
def _ledger() -> Ledger:
    folder = Path(tempfile.mkdtemp(prefix="fluke-tests-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    return Ledger.new(folder / "tests.ledger")


def backtest(
    market: Market, strategy: Strategy, costs: CostModel, *, threads: int | None = None
) -> Results:
    """For tests that are not about the ledger."""
    return real_backtest(market, strategy, costs, _ledger(), threads=threads)
