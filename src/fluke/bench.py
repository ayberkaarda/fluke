"""How fast the engine is. The time to compile it is measured on its own."""

import statistics
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from pydantic import BaseModel, ConfigDict

from fluke import provenance
from fluke.compiled import Floats, thread_limit
from fluke.data.bars import Bars
from fluke.data.synthetic import Weather, World, market
from fluke.engine import CostModel, Strategy, backtest
from fluke.engine.run import BLOCK_BYTES, _run
from fluke.honesty.ledger import Ledger
from fluke.strategies import Crossings

COSTS = CostModel(fee=0.001, spread=0.0005, slippage=0.1)
HOLD = 21
"""Bars for which a random position is held."""


class EngineSpeed(BaseModel):
    """Seconds for one call that measures all variants over all bars, ledger included."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    variants: int
    bars: int
    threads: int
    compile_seconds: float
    """Time to compile the kernel of the engine. It is not part of the other times."""
    engine_seconds: tuple[float, ...]
    """Signals that lie ready in memory."""
    rule_seconds: tuple[float, ...]
    """Signals of moving averages that are computed on the way."""
    origin: provenance.Provenance

    @property
    def engine_median(self) -> float:
        """The middle one of the runs with ready signals."""
        return statistics.median(self.engine_seconds)

    @property
    def rule_median(self) -> float:
        """The middle one of the runs with computed signals."""
        return statistics.median(self.rule_seconds)


@dataclass(frozen=True)
class _Ready:
    """Random positions. They are repeated, because all of them would not fit into the memory."""

    block: Floats
    variants: int
    name: str = "random"

    def signals(self, bars: Bars, first: int, last: int) -> Floats:  # noqa: ARG002
        return self.block[: last - first]


def engine_speed(variants: int, bars: int, threads: int, repeats: int) -> EngineSpeed:
    """Measure the engine on a synthetic market."""
    prices = market(World(weather=Weather.RANDOM_WALK, bars=bars, seed=0))
    random = np.random.default_rng(0)
    rows = min(variants, max(1, BLOCK_BYTES // (8 * bars)))  # As many as the engine asks for.
    throws = random.integers(-1, 2, (rows, bars // HOLD + 1)).astype(np.float64)
    ready = _Ready(np.repeat(throws, HOLD, axis=1)[:, :bars].copy(), variants)

    averages = Crossings(
        tuple((2 + number % 100, 110 + number // 100) for number in range(variants))
    )

    def run(strategy: Strategy) -> None:
        backtest(prices, strategy, COSTS, ledger, threads=threads)

    with tempfile.TemporaryDirectory() as folder, thread_limit(threads):
        ledger = Ledger.new(Path(folder) / "speed.ledger")
        run(_Ready(ready.block, 1))
        compile_seconds = _seconds(_run.recompile)  # type: ignore[attr-defined]
        # The first calls load or compile whatever is still missing.
        run(_Ready(ready.block, 1))
        run(Crossings(averages.pairs[:1]))
        return EngineSpeed(
            variants=variants,
            bars=bars,
            threads=threads,
            compile_seconds=compile_seconds,
            engine_seconds=tuple(_seconds(lambda: run(ready)) for _ in range(repeats)),
            rule_seconds=tuple(_seconds(lambda: run(averages)) for _ in range(repeats)),
            origin=provenance.collect(),
        )


def _seconds(work: Callable[[], object]) -> float:
    start = time.perf_counter()
    work()
    return time.perf_counter() - start
