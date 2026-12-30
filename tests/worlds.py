"""Small markets and strategies for the tests."""

from dataclasses import dataclass

import numpy as np

from fluke.compiled import Floats
from fluke.data.bars import Bars, Market, Origin
from fluke.engine import CostModel

COSTS = CostModel(fee=0.001, spread=0.0004, slippage=0.2)
FREE = CostModel.none()


def from_closes(*close: float, bars_per_year: float = 252.0) -> Market:
    time = np.datetime64("2020-01-01", "us") + np.arange(len(close)) * np.timedelta64(1, "D")
    return Market(
        "made-up", Bars.from_closes(time, np.array(close)), bars_per_year, Origin(source="test")
    )


@dataclass(frozen=True)
class Momentum:
    """Long after a rise over some bars, otherwise short. It only sees the past."""

    lookbacks: tuple[int, ...]
    name: str = "momentum"

    @property
    def variants(self) -> int:
        return len(self.lookbacks)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        rows = np.zeros((last - first, len(bars)))
        for row, back in zip(rows, self.lookbacks[first:last], strict=True):
            row[back:] = np.where(bars.close[back:] >= bars.close[:-back], 1.0, -1.0)
        return rows
