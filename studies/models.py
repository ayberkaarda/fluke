"""What the models are worth against every baseline, in markets whose answer is known.

    uv run python -m studies.models                 the whole study
    uv run python -m studies.models --development   a small run with other seeds

The design is in models_2.toml. The result is models_2.json; `--show` prints it as tables.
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
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np
from scipy import stats

from fluke import provenance
from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.data.nulls import block_bootstrap, permuted
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine import CostModel
from fluke.honesty.ledger import Ledger
from fluke.honesty.verdict import LEVEL, luck_tests
from fluke.models import (
    Answer,
    Forecasts,
    Plan,
    VolatilityModel,
    forecast_direction,
    forecast_volatility,
)
from fluke.models.direction import SURE
from fluke.models.features import REGIMES
from fluke.models.weeks import WeeksReport, forecast_weeks, page_data
from studies.error_rates import interval
from studies.ideal import expected_squares, storms
from studies.runner import run_all, wait_if_paused

HERE: Final = Path(__file__).parent
DESIGN: Final = HERE / "models_2.toml"
RESULT: Final = HERE / "models_2.json"
CHUNK: Final = 5
"""Markets in one job."""
PLAN: Final = Plan()
SOURCES: Final = ("calibrated", "normal")
STATES: Final = ("calm state", "stormy state")
CONTROLS: Final = ("permuted", "redrawn", "signs")
"""Markets that are made of the returns of one with reversal."""
WITHOUT_EDGE: Final = ("none", "hidden", "permuted", "signs")
"""Here a model can find nothing. In redrawn markets it can: they keep the drift of the source."""
SURE_ANSWERS: Final = {
    Answer.LOGISTIC: Answer.LOGISTIC_SURE,
    Answer.BOOSTED: Answer.BOOSTED_SURE,
}

type Row = dict[str, float]
"""The number of the run, and everything that was measured in its market."""


@dataclass(frozen=True)
class Cell:
    """One kind of market."""

    part: str
    weather: str
    edge: str
    bars: int
    seeds: int = 0
    """The number that the seeds are made of. Matched markets come from the same one."""
    sure: tuple[float, ...] = ()
    fee: float = 0.0
    spread: float = 0.0
    slippage: float = 0.0


def once(cell: Cell, base: int, run: int) -> Row:
    """Everything about one market."""
    seeds = np.random.SeedSequence([base, cell.seeds, run]).generate_state(3)
    first, second, third = (int(seed) for seed in seeds)
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "study.ledger")
        if cell.part == "volatility":
            return {"run": run, **_volatility(cell, first, ledger)}
        return {"run": run, **_direction(cell, first, second, third, ledger)}


def _volatility(cell: Cell, seed: int, ledger: Ledger) -> Row:
    world = World(weather=Weather(cell.weather), bars=cell.bars, seed=seed)
    prices = market(world)
    report = forecast_volatility(prices, ledger, PLAN)
    judged = report.judged
    row: Row = {}
    for model, losses in zip(report.models, report.losses, strict=True):
        row[f"loss {model}"] = float(losses[judged].mean())
    ideal = expected_squares(world, prices, PLAN.horizon)[judged]
    row["loss ideal"] = float((np.log(ideal) + report.outcomes[judged] / ideal).mean())
    row["trees"] = float(np.mean(report.trees))
    groups = {"all": np.ones(judged.stop - judged.start, dtype=np.bool_)}
    groups |= {name: report.regimes[judged] == place for place, name in enumerate(REGIMES)}
    if world.weather is Weather.REGIMES:
        # The state in which the first of the next bars moves.
        state = storms(world)[judged.start + 1 : judged.stop + 1]
        groups |= {name: state == place for place, name in enumerate(STATES)}
    for name, chosen in groups.items():
        row[f"count {name}"] = float(chosen.sum())
    for source, reach in zip(SOURCES, (report.reach, report.normal), strict=True):
        held = report.held(reach)
        for m, model in enumerate(report.models):
            for place, level in enumerate(report.levels):
                for name, chosen in groups.items():
                    if name == "all" or level == 0.9:
                        key = f"held {source}|{model}|{level}|{name}"
                        row[key] = float(held[m, place][chosen].sum())
            wide = reach[m, report.levels.index(0.9)][judged]
            missed = np.maximum(np.abs(report.moves[judged]) - wide, 0)
            # The interval score of Gneiting and Raftery (2007), in units of the world's volatility.
            score = (2 * wide + 2 / 0.1 * missed).mean() / world.volatility
            row[f"score {source}|{model}"] = float(score)
    return row


def with_fair_signs(source: Market, seed: int) -> Market:
    """The sizes of the returns in a random order, each up or down by the throw of a coin."""
    random = np.random.default_rng([seed, 3])
    sizes = random.permutation(np.abs(source.bars.returns()))
    signs = 2.0 * random.integers(0, 2, len(sizes)) - 1
    close = source.bars.close[0] * np.cumprod(np.append(1.0, 1 + signs * sizes))
    bars = Bars.from_closes(source.bars.time, close)
    return Market(f"{source.name}-signs-{seed}", bars, source.bars_per_year, source.origin)


def _direction(cell: Cell, first: int, second: int, third: int, ledger: Ledger) -> Row:
    kind, *numbers = cell.edge.split()
    planted = None
    if numbers:
        # Controls come from a market with reversal. With momentum the drift would stay.
        name = "reversal" if kind in CONTROLS else kind
        planted = PlantedSignal(
            kind=SignalKind(name), bars=int(numbers[0]), sharpe=float(numbers[1])
        )
    weather = Weather(cell.weather)
    prices = market(World(weather=weather, bars=cell.bars, seed=first, signal=planted))
    followed = None if prices.truth is None else prices.truth.signal
    if kind in CONTROLS:
        followed = None
        if kind == "permuted":
            prices = permuted(prices, second)
        elif kind == "redrawn":
            prices = block_bootstrap(prices, second, 1)
        else:
            prices = with_fair_signs(prices, second)
    costs = CostModel(fee=cell.fee, spread=cell.spread, slippage=cell.slippage)
    row: Row = {}

    def count(name: str, said: Floats, rose: Floats) -> None:
        moved = ~np.isnan(rose)
        row["bars"] = float(moved.sum())
        row[f"answers {name}"] = float((said[moved] != 0).sum())
        row[f"right {name}"] = float((said[moved] == 2 * rose[moved] - 1).sum())

    # Every setting that is compared goes through the engine and stands in the ledger.
    asked = [Forecasts(PLAN)]
    asked += [Forecasts(PLAN, tuple(SURE_ANSWERS.values()), sure) for sure in cell.sure]
    earned = []
    for place, forecasts in enumerate(asked):
        report = forecast_direction(prices, costs, ledger, forecasts)
        judged = report.judged
        assert report.results.returns is not None  # noqa: S101
        for answer, said, got in zip(
            report.answers, report.signals, report.results.returns, strict=True
        ):
            name = f"{answer}|{forecasts.sure}" if place else str(answer)
            count(name, said[judged], report.rose[judged])
            net = got[judged]
            deviation = net.std(ddof=1)
            ratio = net.mean() / deviation if deviation > 0 else 0.0
            row[f"sharpe {name}"] = float(ratio * math.sqrt(prices.bars_per_year))
            earned.append(net)
        if followed is not None:
            count("ideal", followed[judged], report.rose[judged])
    row["trials"] = float(ledger.trials())
    row["against luck"] = float(luck_tests(np.stack(earned), third).against_luck)
    return row


type Task = tuple[Cell, int, int, int]
"""The cell, the base of the seeds, and the first and last run."""


def job(settings: Task) -> list[Row]:
    """Some markets of one cell."""
    cell, base, first, last = settings
    rows = []
    for run in range(first, last):
        wait_if_paused()
        rows.append(once(cell, base, run))
    return rows


def fits(settings: Task, result: object) -> bool:
    """Whether these are all markets of the job, each with the same finite numbers."""
    _, _, first, last = settings
    if not isinstance(result, list) or len(result) != last - first:
        return False
    for run, row in zip(range(first, last), result, strict=True):
        if not isinstance(row, dict) or row.get("run") != run or row.keys() != result[0].keys():
            return False
        if not all(
            isinstance(value, int | float) and math.isfinite(value) for value in row.values()
        ):
            return False
    return len(result[0]) > 1


def cells(design: dict[str, Any]) -> list[Cell]:
    """All kinds of markets, in a fixed order."""
    bars = design["bars"]
    given = design["direction"]
    costs = {name: given[name] for name in ("fee", "spread", "slippage")}
    found = [
        Cell("volatility", name, "none", bars, number)
        for number, name in enumerate(design["volatility"]["weathers"])
    ]
    for weather in given["weathers"]:
        source = len(found) + [edge.split()[0] for edge in given["edges"]].index("permuted")
        for edge in given["edges"]:
            seeds = source if edge.split()[0] in CONTROLS else len(found)
            found.append(
                Cell("direction", weather, edge, bars, seeds, tuple(given["sure"]), **costs)
            )
    return found


def page(design: dict[str, Any], base: int) -> WeeksReport:
    """The one market that the page shows. Its seed is the one of the first market of the study."""
    given = design["page"]
    seed = int(np.random.SeedSequence([base, 0, 0]).generate_state(1)[0])
    world = World(
        weather=Weather(given["weather"]),
        bars=given["bars"],
        seed=seed,
        volatility=given["volatility"],
        bars_per_year=given["bars_per_year"],
        signal=PlantedSignal.model_validate(given["signal"]),
    )
    costs = CostModel(**{name: given[name] for name in ("fee", "spread", "slippage")})
    with tempfile.TemporaryDirectory() as folder:
        return forecast_weeks(world, costs, Ledger.new(Path(folder) / "page.ledger"))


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
    for number, cell in enumerate(cells(design)):
        wanted = runs or design[cell.part]["runs"]
        plan.append((number, cell, wanted))
        for first in range(0, wanted, CHUNK):
            last = min(first + CHUNK, wanted)
            jobs.append((f"{number}-{first}-{last}", (cell, base, first, last)))
    commit = (origin.commit or "none")[:12]
    kept = HERE / "runs" / f"models-{base}-{digest[:12]}-{commit}.jsonl"
    started = time.monotonic()
    found = run_all(job, jobs, kept, workers, fits=fits)
    print(f"{(time.monotonic() - started) / 60:.1f} minutes")  # noqa: T201
    table = []
    for index, cell, wanted in plan:
        rows: list[Row] = []
        for first in range(0, wanted, CHUNK):
            part = found[f"{index}-{first}-{min(first + CHUNK, wanted)}"]
            assert isinstance(part, list)  # noqa: S101
            rows += part
        table.append(
            {"part": cell.part, "weather": cell.weather, "edge": cell.edge, **columns(rows)}
        )
    told = page(design, base)
    return {
        "design": digest,
        "base": base,
        "origin": origin.model_dump(),
        "cells": table,
        # Without the single weeks. The last ones are in the data of the page.
        "page": {
            name: value for name, value in dataclasses.asdict(told).items() if name != "weeks"
        },
        "page data": page_data(told, origin.commit or "none"),
    }


def columns(rows: list[Row]) -> dict[str, object]:
    """One list for each number, with one value for each market."""
    names = [name for name in rows[0] if name != "run"]
    return {
        "runs": len(rows),
        "values": {name: [_short(row[name]) for row in rows] for name in names},
    }


def _short(value: float) -> float:
    """Six digits, and whole numbers without a point."""
    return int(value) if value == int(value) else float(f"{value:.6g}")


@dataclass(frozen=True)
class Mean:
    """A mean over markets with its standard error."""

    value: float
    error: float
    freedom: float

    def ends(self, level: float = 0.95) -> tuple[float, float]:
        """The interval of Student."""
        reach = float(stats.t.ppf((1 + level) / 2, self.freedom)) * self.error
        return self.value - reach, self.value + reach

    def differs(self, value: float, comparisons: int) -> int:
        """1 if it is above, -1 if it is below, and 0 if neither can be shown."""
        low, high = self.ends(1 - LEVEL / comparisons)
        return int(low > value) - int(high < value)


def mean(values: Floats) -> Mean:
    """Each market counts the same."""
    count = len(values)
    return Mean(float(values.mean()), float(values.std(ddof=1)) / math.sqrt(count), count - 1)


def share(parts: Floats, wholes: Floats) -> Mean:
    """All parts divided by all wholes. The markets are the observations, and not the bars."""
    value = parts.sum() / wholes.sum()
    residuals = (parts - value * wholes) / wholes.mean()
    error = math.sqrt(float((residuals**2).sum()) / (len(parts) - 1) / len(parts))
    return Mean(float(value), error, len(parts) - 1)


def together(strata: list[Mean]) -> Mean:
    """The mean of the kinds of weather, which have the same weight in the design.

    The error comes from inside of each kind only, as the kinds are fixed and not drawn. The degrees
    of freedom are those of Welch and Satterthwaite.
    """
    count = len(strata)
    squares = [(one.error / count) ** 2 for one in strata]
    total = sum(squares)
    rest = sum(square**2 / one.freedom for square, one in zip(squares, strata, strict=True))
    return Mean(
        sum(one.value for one in strata) / count,
        math.sqrt(total),
        total**2 / rest if rest else strata[0].freedom,
    )


def _of(row: dict[str, Any], name: str) -> Floats:
    return np.array(row["values"][name], dtype=np.float64)


def _shown(found: Mean, style: Callable[[float], str]) -> str:
    low, high = found.ends()
    return f"{style(found.value)} ({style(low)} to {style(high)})"


def _percent(value: float) -> str:
    return f"{value:.1%}"


def _loss(value: float) -> str:
    return f"{value:+.4f}"


def _table(head: list[str], lines: list[list[str]]) -> list[str]:
    rows = [head, ["---"] * len(head), *lines]
    return ["| " + " | ".join(row) + " |" for row in rows] + [""]


def shown(result: dict[str, Any]) -> str:
    """The result as Markdown."""
    sizes = [row for row in result["cells"] if row["part"] == "volatility"]
    ways = [row for row in result["cells"] if row["part"] == "direction"]
    return "\n".join(
        [
            *_shown_losses(sizes),
            *_shown_coverage(sizes),
            *_shown_directions(ways),
            *_shown_abstention(ways),
            *_shown_engine(ways),
            *_shown_page(result["page"]),
        ]
    )


def _shown_losses(sizes: list[dict[str, Any]]) -> list[str]:
    baselines = [model for model in VolatilityModel if model is not VolatilityModel.BOOSTED]
    others = [*baselines, "ideal"]
    comparisons = len(sizes) * len(baselines)
    lines = []
    for row in sizes:
        trees = _of(row, f"loss {VolatilityModel.BOOSTED}")
        line = [row["weather"]]
        for other in others:
            found = mean(trees - _of(row, f"loss {other}"))
            says = {-1: "better", 0: "no difference shown", 1: "**worse**"}
            word = "" if other == "ideal" else ", " + says[found.differs(0, comparisons)]
            line.append(_shown(found, _loss) + word)
        lines.append(line)
    gains = []
    for row in sizes:
        first = _of(row, f"loss {VolatilityModel.ALWAYS_THE_MEAN}")
        rest = [*VolatilityModel][1:]
        gains.append(
            [
                row["weather"],
                *(_loss(mean(_of(row, f"loss {m}") - first).value) for m in [*rest, "ideal"]),
                f"{_of(row, 'trees').mean():.0f}",
            ]
        )
    return [
        "Loss of the boosted trees minus the loss of the others. Below 0 the trees are better.",
        "",
        *_table(["World", *map(str, others)], lines),
        "Loss of each minus the loss of the mean.",
        "",
        *_table(["World", *map(str, [*VolatilityModel][1:]), "ideal", "trees grown"], gains),
    ]


def _held(row: dict[str, Any], source: str, model: str, level: float, group: str) -> Mean:
    return share(_of(row, f"held {source}|{model}|{level}|{group}"), _of(row, f"count {group}"))


def _shown_coverage(sizes: list[dict[str, Any]]) -> list[str]:
    trees = VolatilityModel.BOOSTED
    lines = []
    for source in SOURCES:
        for row in sizes:
            found = [_held(row, source, trees, 0.9, name) for name in ("all", *REGIMES)]
            low, high = found[0].ends()
            reached = "yes" if low >= 0.88 and high <= 0.92 else "**no**"
            cells_ = [_shown(one, _percent) for one in found]
            lines.append([row["weather"], source, *cells_, reached])
    levels = []
    for row in sizes:
        for source in SOURCES:
            held = [_held(row, source, trees, level, "all") for level in (0.5, 0.8, 0.9, 0.95)]
            levels.append([row["weather"], source, *(_percent(one.value) for one in held)])
    models = []
    for row in sizes:
        for model in VolatilityModel:
            line = [row["weather"], str(model)]
            for source in SOURCES:
                found = [_held(row, source, model, 0.9, name) for name in ("all", *REGIMES)]
                line.append(" / ".join(_percent(one.value) for one in found))
                line.append(f"{_of(row, f'score {source}|{model}').mean():.2f}")
            models.append(line)
    states = []
    for row in sizes:
        if row["weather"] != Weather.REGIMES:
            continue
        for model in VolatilityModel:
            for source in SOURCES:
                both = [_shown(_held(row, source, model, 0.9, name), _percent) for name in STATES]
                states.append([str(model), source, *both])
    columns_ = ["calibrated", "score", "normal", "score"]
    return [
        "Ranges of 90 % around the forecasts of the boosted trees.",
        "",
        *_table(["World", "Range", "All", *REGIMES, "88 to 92 %"], lines),
        "Every level, boosted trees.",
        "",
        *_table(["World", "Range", "50 %", "80 %", "90 %", "95 %"], levels),
        "Every model: held at 90 % for all / calm / usual / stormy, and the interval score.",
        "",
        *_table(["World", "Model", *columns_], models),
        "By the true state of the world with regimes, which nobody knows at the time.",
        "",
        *_table(["Model", "Range", *STATES], states),
    ]


def _groups(ways: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The cells of each edge, all kinds of weather together."""
    return {
        edge: [row for row in ways if row["edge"] == edge]
        for edge in dict.fromkeys(row["edge"] for row in ways)
    }


def _right(rows: list[dict[str, Any]], name: str) -> Mean | None:
    """The share of right answers, or None if one kind of weather has no answer at all."""
    given = [_of(row, f"answers {name}") for row in rows]
    if not all(answers.sum() for answers in given):
        return None
    return together(
        [share(_of(row, f"right {name}"), n) for row, n in zip(rows, given, strict=True)]
    )


def _kind(edge: str) -> str:
    return edge.split(maxsplit=1)[0]


def _shown_directions(ways: list[dict[str, Any]]) -> list[str]:
    groups = _groups(ways)
    rivals = (*tuple(Answer)[:3], Answer.LOGISTIC)
    learned = tuple(Answer)[3:]
    empty = sum(_kind(edge) in WITHOUT_EDGE for edge in groups)
    planted = sum(_kind(edge) not in (*WITHOUT_EDGE, *CONTROLS) for edge in groups)
    names = [*map(str, Answer), "ideal"]
    lines, against, every = [], [], []
    for edge, rows in groups.items():
        line = [edge]
        for name in names:
            found = _right(rows, name) if f"right {name}" in rows[0]["values"] else None
            text = "" if found is None else _shown(found, _percent)
            false = found and name in learned and _kind(edge) in WITHOUT_EDGE
            if found and false and found.differs(0.5, empty * len(learned)):
                text += " **not 50 %**"
            line.append(text)
        lines.append(line)
        if _kind(edge) not in (*WITHOUT_EDGE, *CONTROLS):
            line = [edge]
            for rival in rivals:
                found = together(
                    [
                        share(
                            _of(row, f"right {Answer.BOOSTED}") - _of(row, f"right {rival}"),
                            _of(row, "bars"),
                        )
                        for row in rows
                    ]
                )
                word = {-1: "**worse**", 0: "no difference shown", 1: "better"}
                line.append(
                    _shown(found, lambda x: f"{100 * x:+.2f}")
                    + ", "
                    + word[found.differs(0, len(rivals) * planted)]
                )
            against.append(line)
        for row in rows:
            cells_ = [_right([row], str(answer)) for answer in Answer]
            every.append(
                [edge, row["weather"], *("" if c is None else _percent(c.value) for c in cells_)]
            )
    return [
        "Share of right answers among those given, the four kinds of weather with equal weights.",
        "",
        *_table(["Planted", *names[:-1], "follower of the signal, all bars"], lines),
        "Right answers of the boosted trees minus those of others, in points of 100 bars.",
        "",
        *_table(["Planted", *map(str, rivals)], against),
        "Each world alone.",
        "",
        *_table(["Planted", "World", *map(str, Answer)], every),
    ]


def _shown_abstention(ways: list[dict[str, Any]]) -> list[str]:
    lines = []
    levels = sorted(
        float(name.partition("|")[2])
        for name in ways[0]["values"]
        if name.startswith(f"answers {Answer.BOOSTED_SURE}|")
    )
    levels = sorted([*levels, SURE])
    for edge, rows in _groups(ways).items():
        for model in SURE_ANSWERS.values():
            line = [edge, str(model)]
            for level in levels:
                key = str(model) if level == SURE else f"{model}|{level}"
                given = together(
                    [share(_of(row, f"answers {key}"), _of(row, "bars")) for row in rows]
                )
                found = _right(rows, key)
                right = "" if found is None else ": " + _shown(found, _percent)
                line.append(f"{given.value:.1%}{right}")
            lines.append(line)
    return [
        "Share of bars with an answer, and the share of right ones among them, by threshold.",
        "",
        *_table(["Planted", "Model", *(f"{level:.0%}" for level in levels)], lines),
    ]


def _shown_engine(ways: list[dict[str, Any]]) -> list[str]:
    def ratio(rows: list[dict[str, Any]], name: str) -> Mean:
        return together([mean(_of(row, f"sharpe {name}")) for row in rows])

    def shown_(one: Mean) -> str:
        return f"{one.value:+.2f} ± {one.value - one.ends()[0]:.2f}"

    def rate(hits: int, runs: int) -> str:
        low, high = interval(hits, runs)
        return f"{hits} of {runs} = {hits / runs:.1%} ({low:.1%} to {high:.1%})"

    lines, gates, verdicts = [], [], []
    for edge, rows in _groups(ways).items():
        lines.append([edge, *(shown_(ratio(rows, str(answer))) for answer in Answer)])
        line = [edge]
        for model in SURE_ANSWERS.values():
            open_, gated = f"{model}|0.0", str(model)
            change = together(
                [mean(_of(row, f"sharpe {gated}") - _of(row, f"sharpe {open_}")) for row in rows]
            )
            line += [shown_(ratio(rows, open_)), shown_(ratio(rows, gated)), shown_(change)]
        gates.append(line)
        hits = [int(_of(row, "against luck").sum()) for row in rows]
        runs = [len(_of(row, "against luck")) for row in rows]
        each = [rate(hit, run) for hit, run in zip(hits, runs, strict=True)]
        verdicts.append([edge, rate(sum(hits), sum(runs)), *each])
    pair = ["always", "only if sure", "difference"]
    return [
        "Annual Sharpe ratio of the judged bars after costs.",
        "",
        *_table(["Planted", *map(str, Answer)], lines),
        "The calibrated chance with and without the threshold: logistic regression, then trees.",
        "",
        *_table(["Planted", *pair, *pair], gates),
        "Both tests speak against luck for the best of all ways that were compared. The interval "
        "of all four is for the mean rate; it is wide enough if the rates differ (Hoeffding 1956).",
        "",
        *_table(["Planted", "all", *(row["weather"] for row in rows)], verdicts),
    ]


def _shown_page(found: dict[str, Any]) -> list[str]:
    def told(name: str) -> str:
        return f"{found[name]['right']} of {found[name]['answered']}"

    return [
        f"The market of the page: seed {found['seed']}, {found['learned']} weeks of learning.",
        "",
        *_table(
            ["Regime", "Promised", "Kept", "Weeks"],
            [
                [str(one[k]) for k in ("regime", "promised", "kept", "weeks")]
                for one in found["coverage"]
            ],
        ),
        f"Opinions right: {told('opinions')}. Always answering: {told('every_week')}. "
        f"Always up: {told('always_up')}.",
        "",
        *_table(
            ["Threshold", "Answered", "Right"],
            [[str(one[k]) for k in ("sure", "answered", "right")] for one in found["abstention"]],
        ),
    ]


def main() -> None:
    """Run the study, or show what it found."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true", help="other seeds, nothing kept")
    parser.add_argument("--runs", type=int, help="markets for each cell, with --development only")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 4))
    parser.add_argument("--show", action="store_true", help="print the kept result")
    given = parser.parse_args()
    if given.show:
        print(shown(json.loads(RESULT.read_text(encoding="utf-8"))))  # noqa: T201
        return
    if given.runs and not given.development:
        parser.error("The main run has the number of markets of its design")
    result = study(development=given.development, workers=given.workers, runs=given.runs)
    if not given.development:
        RESULT.write_text(json.dumps(result) + "\n", encoding="utf-8", newline="\n")
    print(shown(result))  # noqa: T201


if __name__ == "__main__":
    main()
