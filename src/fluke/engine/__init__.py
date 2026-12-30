"""The engine: signals to positions, costs and metrics. It knows nothing about statistics.

`UnauditedSignals` is in `fluke.engine.run` and not here: it is no way to an honest result.
"""

from fluke.engine.costs import CostModel
from fluke.engine.run import (
    Audit,
    FinalResults,
    Metrics,
    Results,
    Strategy,
    StrategyError,
    backtest,
    open_final_period,
)

__all__ = [
    "Audit",
    "CostModel",
    "FinalResults",
    "Metrics",
    "Results",
    "Strategy",
    "StrategyError",
    "backtest",
    "open_final_period",
]
