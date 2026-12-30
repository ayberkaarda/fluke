"""How often the verdict is wrong with nothing but luck, and how often it sees a real edge.

    uv run python -m studies.error_rates                 the whole study
    uv run python -m studies.error_rates --development   a small run with other seeds

The design is in error_rates.toml. The result is error_rates.json; `--show` prints it as tables.
"""

import argparse
import hashlib
import json
import math
import os
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np
from scipy import stats

from fluke import provenance
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine import CostModel, Strategy, backtest
from fluke.honesty.ledger import Ledger
from fluke.honesty.verdict import LEVEL, luck_tests
from fluke.strategies import CoinFlips, Crossings, Momentum
from studies.runner import run_all, wait_if_paused

HERE: Final = Path(__file__).parent
DESIGN: Final = HERE / "error_rates.toml"
RESULT: Final = HERE / "error_rates.json"
SIGNAL_BARS: Final = 20
CHUNK: Final = 25
"""Runs in one job."""


@dataclass(frozen=True)
class Cell:
    """One combination of settings."""

    weather: str
    returns: int
    trials: int
    family: str
    sharpe: float
    fee: float
    spread: float
    slippage: float


type Row = tuple[float, float, float, float]
"""The p-values of the deflated Sharpe ratio and of the reality check, the probability of
overfitting, and the p-value of the best variant if nobody counts the trials."""


def family(name: str, trials: int, seed: int) -> Strategy:
    """The variants that are tried."""
    if name == "unrelated":
        return CoinFlips(trials, 5, seed)
    if name == "related":
        grids = {
            10: ((5, 10), range(30, 111, 20)),
            100: (range(2, 21, 2), range(30, 121, 10)),
            1000: (range(2, 27), range(30, 187, 4)),
        }
        shorts, longs = grids[trials]
        return Crossings(tuple((short, long) for short in shorts for long in longs))
    if name == "momentum":
        few = (2, 5, 10, 15, SIGNAL_BARS, 30, 40, 60, 90, 120)
        return Momentum(few if trials == 10 else tuple(range(1, trials + 1)))
    raise ValueError(f"There is no family {name}")


def once(cell: Cell, base: int, number: int, run: int) -> Row:
    """One market, all variants, and what the methods say about the best one."""
    seeds = np.random.SeedSequence([base, number, run]).generate_state(3)
    world_seed, strategy_seed, bootstrap_seed = (int(seed) for seed in seeds)
    planted = None
    if cell.sharpe:
        planted = PlantedSignal(kind=SignalKind.MOMENTUM, bars=SIGNAL_BARS, sharpe=cell.sharpe)
    world = World(
        weather=Weather(cell.weather), bars=cell.returns + 1, seed=world_seed, signal=planted
    )
    costs = CostModel(fee=cell.fee, spread=cell.spread, slippage=cell.slippage)
    strategy = family(cell.family, cell.trials, strategy_seed)
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "study.ledger")
        results = backtest(market(world), strategy, costs, ledger, keep_returns=True)
    assert results.returns is not None  # noqa: S101
    found = luck_tests(results.returns, bootstrap_seed)
    alone = 1 - found.record.probability_above(0)
    overfitting = math.nan if found.overfitting is None else found.overfitting
    return found.deflated, found.reality, overfitting, alone


def job(settings: tuple[Cell, int, int, int, int]) -> list[Row]:
    """Some runs of one cell."""
    cell, base, number, first, last = settings
    rows = []
    for run in range(first, last):
        wait_if_paused()
        rows.append(once(cell, base, number, run))
    return rows


def cells(design: dict[str, dict[str, object]], part: str) -> list[Cell]:
    """All combinations of a part of the design, in a fixed order."""
    given = design[part]

    def values(name: str) -> list[object]:
        found = given[name]
        assert isinstance(found, list)  # noqa: S101
        return found

    costs = {name: float(str(given[name])) for name in ("fee", "spread", "slippage")}
    families = values("families") if part == "null" else ["momentum"]
    sharpes = [0.0] if part == "null" else values("sharpes")
    return [
        Cell(str(weather), int(str(n)), int(str(k)), str(kind), float(str(sharpe)), **costs)
        for weather in values("weathers")
        for n in values("returns")
        for k in values("trials")
        for kind in families
        for sharpe in sharpes
    ]


def interval(hits: int, runs: int) -> tuple[float, float]:
    """Two-sided 95 % Clopper-Pearson interval."""
    low = stats.beta.ppf(0.025, hits, runs - hits + 1) if hits else 0.0
    high = stats.beta.ppf(0.975, hits + 1, runs - hits) if hits < runs else 1.0
    return float(low), float(high)


def counted(rows: list[Row]) -> dict[str, int]:
    """How often each method speaks against luck."""
    table = np.array(rows, dtype=np.float64)
    against = table <= LEVEL
    deflated, reality, overfitting, alone = against.T
    verdict = deflated & reality
    opinions = deflated.astype(int) + reality + overfitting
    return {
        "runs": len(rows),
        "verdict": int(verdict.sum()),
        "deflated": int(deflated.sum()),
        "reality": int(reality.sum()),
        "overfitting": int(overfitting.sum()),
        "disagreement": int(((opinions > 0) & (opinions < 3)).sum()),
        "trials_not_counted": int(alone.sum()),
    }


def study(*, development: bool, workers: int, runs: int | None) -> dict[str, object]:
    """Run everything that is not done yet."""
    text = DESIGN.read_bytes()
    design = tomllib.loads(text.decode())
    base = design["development_base" if development else "main_base"]
    digest = hashlib.sha256(text).hexdigest()
    origin = provenance.collect()
    if not development and origin.modified:
        sys.exit("Commit everything first, so that the result belongs to a commit")
    jobs: list[tuple[str, tuple[Cell, int, int, int, int]]] = []
    plan: list[tuple[str, int, Cell, int]] = []
    number = 0
    for part in ("null", "skill"):
        for cell in cells(design, part):
            wanted = runs or int(design[part]["runs"])
            plan.append((part, number, cell, wanted))
            for first in range(0, wanted, CHUNK):
                last = min(first + CHUNK, wanted)
                jobs.append((f"{number}-{first}-{last}", (cell, base, number, first, last)))
            number += 1
    # The largest first, so that no single one is left at the end.
    jobs.sort(key=lambda item: -item[1][0].trials * item[1][0].returns)
    kept = (
        HERE / "runs" / f"error-rates-{base}-{digest[:12]}-{(origin.commit or 'none')[:12]}.jsonl"
    )
    started = time.monotonic()
    found = run_all(job, jobs, kept, workers)
    print(f"{(time.monotonic() - started) / 60:.1f} minutes")  # noqa: T201
    table = []
    for part, index, cell, wanted in plan:
        rows: list[Row] = []
        for first in range(0, wanted, CHUNK):
            part_rows = found[f"{index}-{first}-{min(first + CHUNK, wanted)}"]
            assert isinstance(part_rows, list)  # noqa: S101
            rows += [(float(a), float(b), float(c), float(d)) for a, b, c, d in part_rows]
        table.append({"part": part, **vars(cell), **counted(rows)})
    return {
        "design": digest,
        "base": base,
        "origin": origin.model_dump(),
        "cells": table,
    }


def _rate(hits: int, runs: int) -> str:
    low, high = interval(hits, runs)
    return f"{hits / runs:.1%} ({low:.1%} to {high:.1%})"


def _sum(rows: list[dict[str, int]], name: str) -> int:
    return sum(row[name] for row in rows)


def shown(result: dict[str, object]) -> str:
    """The result as Markdown."""
    table = result["cells"]
    assert isinstance(table, list)  # noqa: S101
    null = [row for row in table if row["part"] == "null"]
    skill = [row for row in table if row["part"] == "skill"]
    lines = [
        "| Trials | Runs | Verdict against luck | Deflated Sharpe alone | Reality check alone "
        "| Trials not counted |",
        "|---|---|---|---|---|---|",
    ]
    reached = True
    for trials in sorted({row["trials"] for row in null}):
        rows = [row for row in null if row["trials"] == trials]
        runs = _sum(rows, "runs")
        reached &= interval(_sum(rows, "verdict"), runs)[1] <= LEVEL
        rates = [
            _rate(_sum(rows, name), runs)
            for name in ("verdict", "deflated", "reality", "trials_not_counted")
        ]
        lines.append(f"| {trials:,} | {runs:,} | {' | '.join(rates)} |")
    limit = LEVEL / len(null)
    for name in ("verdict", "deflated", "reality"):
        high = [row for row in null if stats.binom.sf(row[name] - 1, row["runs"], LEVEL) < limit]
        lines += ["", f"Cells of {len(null)} that are too high, {name}: {len(high)}"]
        lines += [
            f"- {row['weather']}, {row['returns']} returns, {row['trials']} {row['family']}: "
            f"{_rate(row[name], row['runs'])}"
            for row in high
        ]
    lines += ["", f"Target reached: {'yes' if reached else 'no'}", ""]
    for key in ("weather", "returns", "family"):
        lines += [f"| {key} | Runs | Verdict | Deflated | Reality check |", "|---|---|---|---|---|"]
        for value in dict.fromkeys(row[key] for row in null):
            rows = [row for row in null if row[key] == value]
            runs = _sum(rows, "runs")
            rates = [_rate(_sum(rows, name), runs) for name in ("verdict", "deflated", "reality")]
            lines.append(f"| {value} | {runs:,} | {' | '.join(rates)} |")
        lines.append("")
    lengths = sorted({row["returns"] for row in skill})
    for trials in sorted({row["trials"] for row in skill}):
        for name in ("verdict", "reality"):
            lines += [
                f"Detected with {trials} trials, {name}, all kinds of weather together:",
                "",
                "| True Sharpe ratio | " + " | ".join(f"{n:,} returns" for n in lengths) + " |",
                "|---" * (len(lengths) + 1) + "|",
            ]
            for sharpe in sorted({row["sharpe"] for row in skill}):
                rates = []
                for n in lengths:
                    rows = [
                        row
                        for row in skill
                        if (row["trials"], row["sharpe"], row["returns"]) == (trials, sharpe, n)
                    ]
                    rates.append(_rate(_sum(rows, name), _sum(rows, "runs")))
                lines.append(f"| {sharpe} | {' | '.join(rates)} |")
            lines.append("")
    total = _sum(table, "runs")
    lines.append(f"The methods disagreed in {_sum(table, 'disagreement') / total:.1%} of all runs.")
    return "\n".join(lines)


def main() -> None:
    """Run the study, or show what it found."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true", help="other seeds, nothing kept")
    parser.add_argument("--runs", type=int, help="runs for each cell, with --development only")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    parser.add_argument("--show", action="store_true", help="print the kept result")
    given = parser.parse_args()
    if given.show:
        print(shown(json.loads(RESULT.read_text(encoding="utf-8"))))  # noqa: T201
        return
    if given.runs and not given.development:
        parser.error("The main run has the number of runs of its design")
    result = study(development=given.development, workers=given.workers, runs=given.runs)
    if not given.development:
        text = json.dumps(result, indent=1) + "\n"
        RESULT.write_text(text, encoding="utf-8", newline="\n")
    print(shown(result))  # noqa: T201


if __name__ == "__main__":
    main()
