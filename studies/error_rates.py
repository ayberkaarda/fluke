"""How often the verdict is wrong with nothing but luck, and how often it sees a real edge.

    uv run python -m studies.error_rates                 the whole study
    uv run python -m studies.error_rates --development   a small run with other seeds

The design is in error_rates_2.toml. The result is error_rates_2.json; `--show` prints it as tables.
"""

import argparse
import dataclasses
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
from typing import Any, Final

import numpy as np
from scipy import stats

from fluke import provenance
from fluke.compiled import Floats
from fluke.data.bars import Market
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine import CostModel, Strategy, backtest
from fluke.honesty.ledger import Ledger
from fluke.honesty.verdict import (
    LEVEL,
    LuckTests,
    MethodName,
    NoVerdict,
    audit,
    luck_tests,
)
from fluke.strategies import CoinFlips, Crossings, Momentum
from studies.runner import run_all, wait_if_paused

HERE: Final = Path(__file__).parent
DESIGN: Final = HERE / "error_rates_2.toml"
RESULT: Final = HERE / "error_rates_2.json"
SIGNAL_BARS: Final = 20
CHUNK: Final = 25
"""Runs in one job."""


@dataclass(frozen=True)
class Cell:
    """One combination of settings."""

    part: str
    weather: str
    """Or the kind of dependence."""
    returns: int
    trials: int
    family: str
    sharpe: float
    fee: float
    spread: float
    slippage: float
    final: int = 0
    earlier: int = 0


type Row = tuple[int, float, float, float, float, float]
"""The number of the run, the p-values of the deflated Sharpe ratio and of the reality check, the
probability of overfitting, the p-value of the best variant if nobody counts the trials, and the
one of the final period. NaN stands for what was not computed."""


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
    seeds = np.random.SeedSequence([base, number, run]).generate_state(4)
    first, second, third, fourth = (int(seed) for seed in seeds)
    if cell.part == "persistent":
        return _row(run, luck_tests(persistent(cell, first), third))
    planted = None
    if cell.sharpe:
        planted = PlantedSignal(kind=SignalKind.MOMENTUM, bars=SIGNAL_BARS, sharpe=cell.sharpe)
    weather, bars = Weather(cell.weather), cell.returns + cell.final + 1
    whole = market(World(weather=weather, bars=bars, seed=first, signal=planted))
    costs = CostModel(fee=cell.fee, spread=cell.spread, slippage=cell.slippage)
    strategy = family(cell.family, cell.trials, second)
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "study.ledger")
        if cell.part == "whole":
            other = market(World(weather=weather, bars=cell.returns + 1, seed=fourth))
            return _way_of_a_user(cell, run, whole, other, strategy, costs, ledger, third)
        results = backtest(whole, strategy, costs, ledger, keep_returns=True)
    assert results.returns is not None  # noqa: S101
    return _row(run, luck_tests(results.returns, third))


def _row(run: int, found: LuckTests) -> Row:
    overfitting = math.nan if found.overfitting is None else found.overfitting
    alone = 1 - found.record.probability_above(0)
    return run, found.deflated, found.reality, overfitting, alone, math.nan


def _way_of_a_user(
    cell: Cell,
    run: int,
    whole: Market,
    other: Market,
    strategy: Strategy,
    costs: CostModel,
    ledger: Ledger,
    seed: int,
) -> Row:
    searched = dataclasses.replace(whole, bars=whole.bars[: cell.returns + 1], truth=None)
    for place, prices in enumerate((searched, other)):
        backtest(prices, CoinFlips(cell.earlier, 5, seed + place), costs, ledger)
    found = audit(searched, strategy, costs, ledger, final=whole, seed=seed)
    if isinstance(found, NoVerdict):
        raise ValueError(f"No verdict in run {run} of {cell}: {found.reason}")
    values = {method.name: method.value for method in found.methods}
    return (
        run,
        values[MethodName.DEFLATED_SHARPE],
        values[MethodName.REALITY_CHECK],
        values.get(MethodName.OVERFITTING, math.nan),
        math.nan,
        values[MethodName.NEW_DATA],
    )


def persistent(cell: Cell, seed: int) -> Floats:
    """Returns that are worth nothing and depend on the ones before them."""
    random = np.random.default_rng(seed)
    kind, size = cell.weather.split()
    # The last row is common to all variants, if there are several.
    rows = cell.trials + (cell.trials > 1)
    if kind == "memory":
        memory = float(size)
        values = random.standard_normal((rows, cell.returns))
        values[:, 0] /= math.sqrt(1 - memory**2)
        for t in range(1, cell.returns):
            values[:, t] += memory * values[:, t - 1]
    else:
        length = int(size)
        signs = 2.0 * random.integers(0, 2, (rows, cell.returns // length + 2)) - 1
        starts = random.integers(0, length, rows)
        places = (np.arange(cell.returns) + starts[:, None]) // length
        values = np.stack([sign[place] for sign, place in zip(signs, places, strict=True)])
        values += 0.1 * random.standard_normal(values.shape)
    returns: Floats = 0.01 * (values if rows == 1 else values[:-1] + values[-1])
    return returns


type Task = tuple[Cell, int, int, int, int]
"""The cell, the base of the seeds, the number of the cell, and the first and last run."""


def job(settings: Task) -> list[Row]:
    """Some runs of one cell."""
    cell, base, number, first, last = settings
    rows = []
    for run in range(first, last):
        wait_if_paused()
        rows.append(once(cell, base, number, run))
    return rows


def fits(settings: Task, result: object) -> bool:
    """Whether these are all runs of the job, each with its numbers."""
    _, _, _, first, last = settings
    if not isinstance(result, list) or len(result) != last - first:
        return False
    for run, row in zip(range(first, last), result, strict=True):
        if not isinstance(row, list | tuple) or len(row) != 6 or row[0] != run:
            return False
        if not all(isinstance(value, int | float) for value in row):
            return False
        if not all(0 <= value <= 1 or math.isnan(value) for value in row[1:]):
            return False
        if math.isnan(row[1]) or math.isnan(row[2]):
            return False
    return True


PARTS: Final = ("null", "skill", "persistent", "whole")
WITH_EDGE: Final = {"fee": 0.0002, "spread": 0.0002, "slippage": 0.05}


def cells(design: dict[str, dict[str, object]], part: str) -> list[Cell]:
    """All combinations of a part of the design, in a fixed order."""
    given = design[part]

    def values(name: str) -> list[object]:
        found = given[name]
        assert isinstance(found, list)  # noqa: S101
        return found

    if part == "persistent":
        return [
            Cell(part, str(kind), int(str(n)), int(str(k)), "noise", 0.0, 0.0, 0.0, 0.0)
            for kind in values("kinds")
            for n in values("returns")
            for k in values("trials")
        ]
    costs = {name: float(str(given[name])) for name in ("fee", "spread", "slippage")}
    sizes = {name: int(str(given.get(name, 0))) for name in ("final", "earlier")}
    kinds = [(str(name), 0.0, costs) for name in given.get("families", ())]  # type: ignore[attr-defined]
    if "sharpes" in given:
        edge = WITH_EDGE if part == "whole" else costs
        kinds += [("momentum", float(str(sharpe)), edge) for sharpe in values("sharpes")]
    return [
        Cell(part, str(weather), int(str(n)), int(str(k)), kind, sharpe, **paid, **sizes)  # type: ignore[arg-type]
        for weather in values("weathers")
        for n in values("returns")
        for k in values("trials")
        for kind, sharpe, paid in kinds
    ]


def interval(hits: int, runs: int) -> tuple[float, float]:
    """Two-sided 95 % Clopper-Pearson interval.

    It also holds for the mean rate of several cells with the same number of runs each, as the
    sum of unequal chances varies less than a binomial number (Hoeffding 1956).
    """
    low = stats.beta.ppf(0.025, hits, runs - hits + 1) if hits else 0.0
    high = stats.beta.ppf(0.975, hits + 1, runs - hits) if hits < runs else 1.0
    return float(low), float(high)


def counted(rows: list[Row]) -> dict[str, int]:
    """How often each method speaks against luck."""
    table = np.array(rows, dtype=np.float64)
    against = table <= LEVEL
    _, deflated, reality, overfitting, alone, new = against.T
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
        "with_final": int((verdict & new).sum()),
    }


def _size(cell: Cell) -> int:
    """About how much there is to compute. A whole way needs many runs of the detector."""
    return cell.returns * (cell.trials + (2000 if cell.part == "whole" else 0))


def study(*, development: bool, workers: int, runs: int | None) -> dict[str, object]:
    """Run everything that is not done yet."""
    text = DESIGN.read_bytes()
    design = tomllib.loads(text.decode())
    base = design["development_base" if development else "main_base"]
    digest = hashlib.sha256(text).hexdigest()
    origin = provenance.collect()
    if not development and origin.modified:
        sys.exit("Commit everything first, so that the result belongs to a commit")
    jobs: list[tuple[str, Task]] = []
    plan: list[tuple[int, Cell, int]] = []
    number = 0
    for part in PARTS:
        for cell in cells(design, part):
            wanted = runs or int(design[part]["runs"])
            plan.append((number, cell, wanted))
            for first in range(0, wanted, CHUNK):
                last = min(first + CHUNK, wanted)
                jobs.append((f"{number}-{first}-{last}", (cell, base, number, first, last)))
            number += 1
    # The largest first, so that no single one is left at the end.
    jobs.sort(key=lambda item: -_size(item[1][0]))
    kept = (
        HERE / "runs" / f"error-rates-{base}-{digest[:12]}-{(origin.commit or 'none')[:12]}.jsonl"
    )
    started = time.monotonic()
    found = run_all(job, jobs, kept, workers, fits=fits)
    print(f"{(time.monotonic() - started) / 60:.1f} minutes")  # noqa: T201
    table = []
    for index, cell, wanted in plan:
        rows: list[Row] = []
        for first in range(0, wanted, CHUNK):
            part_rows = found[f"{index}-{first}-{min(first + CHUNK, wanted)}"]
            assert isinstance(part_rows, list)  # noqa: S101
            rows += part_rows
        table.append({**vars(cell), **counted(rows)})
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
    return "\n".join([*lines, *_shown_persistent(table), *_shown_whole(table)])


def _shown_persistent(table: list[dict[str, Any]]) -> list[str]:
    found = [row for row in table if row["part"] == "persistent"]
    limit = LEVEL / len(found)
    lines = [
        "",
        "Persistent returns that are worth nothing, all numbers of trials together. `!` marks a "
        "cell that is too high.",
        "",
        "| Kind | Returns | Verdict | 1 trial | 10 trials | 100 trials | Deflated | Reality |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key in dict.fromkeys((row["weather"], row["returns"]) for row in found):
        rows = [row for row in found if (row["weather"], row["returns"]) == key]
        runs = _sum(rows, "runs")
        single = [
            f"{row['verdict'] / row['runs']:.1%}"
            + ("!" if stats.binom.sf(row["verdict"] - 1, row["runs"], LEVEL) < limit else "")
            for row in rows
        ]
        all_of, *each = [
            _rate(_sum(rows, name), runs) for name in ("verdict", "deflated", "reality")
        ]
        lines.append(f"| {key[0]} | {key[1]:,} | {' | '.join([all_of, *single, *each])} |")
    return lines


def _shown_whole(table: list[dict[str, Any]]) -> list[str]:
    found = [row for row in table if row["part"] == "whole"]
    lines = [
        "",
        "The way of a user, with earlier trials in the ledger:",
        "",
        "| Edge | Trials | Runs | Verdict from the search | With the final period |",
        "|---|---|---|---|---|",
    ]
    for key in sorted({(row["sharpe"], row["trials"]) for row in found}):
        rows = [row for row in found if (row["sharpe"], row["trials"]) == key]
        runs = _sum(rows, "runs")
        rates = [_rate(_sum(rows, name), runs) for name in ("verdict", "with_final")]
        lines.append(f"| {key[0]} | {key[1]} | {runs:,} | {' | '.join(rates)} |")
    return lines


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
