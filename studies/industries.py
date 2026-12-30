"""Well-known rules on the daily returns of US industries, beside worlds in which order is luck.

    uv run fluke data french --industries 10 --accept-terms
    uv run python -m studies.industries                 the whole study
    uv run python -m studies.industries --development   a small run with made-up markets

The design is in industries.toml. The result is industries.json; `--show` prints it as tables. The
returns, and the ledger that knows them, stay in the folder of the data.
"""

import argparse
import dataclasses
import hashlib
import json
import os
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from fluke import provenance
from fluke.cli import FOLDER
from fluke.compiled import Floats
from fluke.data import store
from fluke.data.bars import Bars, Market, Origin
from fluke.data.nulls import block_bootstrap, permuted
from fluke.engine import CostModel, Strategy, backtest
from fluke.honesty.ledger import Ledger
from fluke.honesty.sharpe import sharpe_ratios
from fluke.honesty.verdict import LEVEL, Judgement, MethodName, StepName, audit
from fluke.strategies import BandReversal, Breakouts, Crossings, Momentum
from studies.error_rates import interval
from studies.runner import run_all, wait_if_paused

HERE: Final = Path(__file__).parent
DESIGN: Final = HERE / "industries.toml"
RESULT: Final = HERE / "industries.json"
WORLDS: Final = ("permutation", "bootstrap")
REAL: Final = "real"
CHUNK: Final = 5
"""Worlds in one job."""
POINTS: Final = (0.05, 0.5, 0.95)


@dataclass(frozen=True)
class Task:
    """The real data of one part, or some worlds made from them."""

    folder: str
    part: str
    kind: str
    base: int
    panel: str
    """Checksum of the bars."""
    first: int = 0
    last: int = 1


def families(design: dict[str, Any]) -> dict[str, Strategy]:
    """The rules, in a fixed order."""
    given = design["families"]
    return {
        "momentum": Momentum(tuple(given["momentum"])),
        "breakouts": Breakouts(tuple(given["breakouts"])),
        "crossings": Crossings(tuple((short, long) for short, long in given["crossings"])),
        "band-reversal": BandReversal(
            tuple((bars, float(width)) for bars, width in given["band-reversal"])
        ),
    }


def setting(strategy: Strategy, variant: int) -> str:
    """The parameters of one variant."""
    match strategy:
        case Momentum():
            return f"{strategy.lookbacks[variant]} days"
        case Breakouts():
            return f"{strategy.windows[variant]} days"
        case Crossings():
            short, long = strategy.pairs[variant]
            return f"{short} against {long} days"
        case BandReversal():
            bars, width = strategy.settings[variant]
            return f"{bars} days, {width} deviations"
    raise ValueError(f"{strategy.name} is not in the study")


def part_of(market: Market, dates: dict[str, Any]) -> tuple[Market, int]:
    """The bars of one part, and how many of them belong to the search."""
    start, final, end = (
        int(np.searchsorted(market.bars.time, np.datetime64(dates[name], "us")))
        for name in ("start", "final", "end")
    )
    return dataclasses.replace(market, bars=market.bars[start:end], findings=()), final - start


def shuffled(market: Market, known: int, kind: str, seeds: tuple[int, int], block: int) -> Market:
    """The days before and after the start of the final period in another order, each for itself."""

    def anew(bars: Bars, seed: int) -> Floats:
        piece = dataclasses.replace(market, bars=bars)
        other = (
            permuted(piece, seed) if kind == "permutation" else block_bootstrap(piece, seed, block)
        )
        return other.bars.close

    bars = market.bars
    search, final = anew(bars[:known], seeds[0]), anew(bars[known - 1 :], seeds[1])
    close = np.concatenate([search, final[1:] / final[0] * search[-1]])
    return dataclasses.replace(market, bars=Bars.from_closes(bars.time, close))


type Best = tuple[float, int, str, int]
"""Sharpe ratio after costs, number of the market, family and variant."""


def search(
    markets: list[Market], rules: dict[str, Strategy], costs: CostModel, ledger: Ledger
) -> list[Best]:
    """Run everything, and return the best variant of each family in each market."""
    found: list[Best] = []
    for place, market in enumerate(markets):
        for name, rule in rules.items():
            ratios = backtest(market, rule, costs, ledger).metrics.sharpe
            best = int(np.nanargmax(ratios))
            found.append((float(ratios[best]), place, name, best))
    return found


def winner_of(found: list[Best]) -> Best:
    """The highest ratio, and the first one of equal ones."""
    return max(found, key=lambda best: best[0])


def told(verdict: Judgement) -> dict[str, Any]:
    """The figures of a verdict that the design names."""
    steps = {step.name: step for step in verdict.steps}
    costs, trials = steps[StepName.COSTS], steps[StepName.TRIALS]
    assert costs.after is not None  # noqa: S101
    assert trials.after is not None  # noqa: S101
    new = steps.get(StepName.NEW_DATA)
    values = {method.name: method.value for method in verdict.methods}
    return {
        "variant": verdict.variant,
        "gross": costs.before.value,
        "net": costs.after.value,
        "net_low": costs.after.low,
        "net_high": costs.after.high,
        "luck": costs.after.value - trials.after.value,
        "trials": verdict.trials,
        "effective_trials": verdict.effective_trials,
        "reality": values[MethodName.REALITY_CHECK],
        "deflated": values[MethodName.DEFLATED_SHARPE],
        "overfitting": values.get(MethodName.OVERFITTING),
        "new_data": values.get(MethodName.NEW_DATA),
        "final": None if new is None or new.after is None else new.after.value,
        "final_low": None if new is None or new.after is None else new.after.low,
        "final_high": None if new is None or new.after is None else new.after.high,
        "from_search": max(values[MethodName.REALITY_CHECK], values[MethodName.DEFLATED_SHARPE])
        <= LEVEL,
        "conclusion": str(verdict.conclusion),
    }


def _judged(verdict: object) -> Judgement:
    if not isinstance(verdict, Judgement):
        raise TypeError(f"There is no verdict: {verdict}")
    return verdict


def _holding(returns: Floats, bars_per_year: float) -> float:
    return float(sharpe_ratios(returns[None, :])[0] * np.sqrt(bars_per_year))


def way(
    whole: list[Market],
    known: int,
    rules: dict[str, Strategy],
    costs: CostModel,
    ledger: Ledger,
    seed: int,
    *,
    every: bool,
) -> dict[str, Any]:
    """All steps of the design. `every` gives a verdict to each family in each market, too."""
    markets = [dataclasses.replace(m, bars=m.bars[:known]) for m in whole]
    found = search(markets, rules, costs, ledger)
    answer: dict[str, Any] = {
        "families": {name: max(best[0] for best in found if best[2] == name) for name in rules}
    }
    if every:
        answer["cells"] = []
        for _, place, name, _ in found:
            wait_if_paused()
            verdict = _judged(audit(markets[place], rules[name], costs, ledger, seed=seed))
            shown = {"market": markets[place].name, "family": name, **told(verdict)}
            # These belong to the winner. A run that goes on after the opening must not differ.
            for name_of_final in ("new_data", "final", "final_low", "final_high", "conclusion"):
                del shown[name_of_final]
            shown["setting"] = setting(rules[name], verdict.variant)
            answer["cells"].append(shown)
    _, place, name, _ = winner_of(found)
    final = _judged(
        audit(markets[place], rules[name], costs, ledger, final=whole[place], seed=seed)
    )
    returns = whole[place].bars.returns()
    year = whole[place].bars_per_year
    answer["winner"] = {
        "market": whole[place].name,
        "family": name,
        "setting": setting(rules[name], final.variant),
        **told(final),
        "holding": _holding(returns[: known - 1], year),
        "holding_final": _holding(returns[known - 1 :], year),
    }
    return answer


def _load(folder: Path, industries: int) -> list[Market]:
    files = sorted(folder.glob(f"french-{industries}-*.parquet"))
    if len(files) != industries:
        sys.exit(
            f"{folder} has {len(files)} of {industries} portfolios. Get them with\n"
            f"  fluke data french --industries {industries} --accept-terms"
        )
    markets = [store.load(file) for file in files]
    if any(not np.array_equal(m.bars.time, markets[0].bars.time) for m in markets):
        sys.exit("The portfolios do not have the same days")
    return markets


def panel_key(markets: list[Market]) -> str:
    """A checksum of all names, times and prices, so that results belong to exactly these."""
    parts = [f"{market.name} {market.bars.fingerprint()}" for market in markets]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def job(task: Task) -> list[dict[str, Any]]:
    """The real data once, or some worlds."""
    design = tomllib.loads(DESIGN.read_text(encoding="utf-8"))
    rules, costs = families(design), CostModel(**design["costs"])
    folder = Path(task.folder)
    markets = _load(folder, design["industries"])
    if panel_key(markets) != task.panel:
        sys.exit("The portfolios were changed while the study was running")
    cut = [part_of(market, design["parts"][task.part]) for market in markets]
    whole, known = [market for market, _ in cut], cut[0][1]
    if task.kind == REAL:
        path = ledger_path(folder, task.part)
        ledger = Ledger(path) if path.exists() else Ledger.new(path)
        return [way(whole, known, rules, costs, ledger, task.base, every=True)]
    rows = []
    for world in range(task.first, task.last):
        wait_if_paused()
        place = [task.base, list(design["parts"]).index(task.part), WORLDS.index(task.kind), world]
        first, second, third = (
            int(seed) for seed in np.random.SeedSequence(place).generate_state(3)
        )
        # The same seeds for all portfolios, so that their days stay together.
        other = [shuffled(m, known, task.kind, (first, second), design["block"]) for m in whole]
        with tempfile.TemporaryDirectory() as place_of_ledger:
            ledger = Ledger.new(Path(place_of_ledger) / "world.ledger")
            rows.append(way(other, known, rules, costs, ledger, third, every=False))
    return rows


def ledger_path(folder: Path, part: str) -> Path:
    """Next to the returns, because it knows them."""
    digest = hashlib.sha256(DESIGN.read_bytes()).hexdigest()
    return folder / f"industries-{part}-{digest[:12]}.ledger"


def fits(task: Task, result: object) -> bool:
    """Whether every world of the job is there with all of its figures."""
    if not isinstance(result, list) or len(result) != task.last - task.first:
        return False
    needed = {"families", "winner"} | ({"cells"} if task.kind == REAL else set())
    return all(
        isinstance(row, dict)
        and set(row) == needed
        and isinstance(row["winner"], dict)
        and {"net", "final", "reality", "from_search", "conclusion"} <= set(row["winner"])
        for row in result
    )


def made_up(folder: Path, seed: int, design: dict[str, Any]) -> None:
    """Ten markets without any pattern that rise and resemble each other, for development."""
    first = min(part["start"] for part in design["parts"].values())
    last = max(part["end"] for part in design["parts"].values())
    days = np.arange(np.datetime64(first), np.datetime64(last))
    time_ = days[np.is_busday(days)].astype("datetime64[us]")
    random = np.random.default_rng(seed)
    common = random.standard_normal(len(time_))
    count = design["industries"]
    for number in range(count):
        moves = 0.0004 + 0.008 * common + 0.006 * random.standard_normal(len(time_))
        store.save(
            Market(
                name=f"french-{count}-made-up-{number}",
                bars=Bars.from_closes(time_, 100 * np.cumprod(1 + moves)),
                bars_per_year=252.0,
                origin=Origin(source="made up", checksum="made up", synthetic=True),
            ),
            folder / f"french-{count}-made-up-{number}.parquet",
        )


def summed_up(rows: list[dict[str, Any]], real: dict[str, Any]) -> dict[str, Any]:
    """What the worlds show, beside the real result."""

    def points(values: list[float]) -> list[float]:
        return [float(point) for point in np.quantile(values, POINTS)]

    def rare(values: list[float], reached: float) -> float:
        """The chance of at least this, by the rank among the worlds."""
        return (1 + sum(value >= reached for value in values)) / (1 + len(values))

    winners = [row["winner"] for row in rows]
    finals = [winner["final"] for winner in winners if winner["final"] is not None]
    nets = [winner["net"] for winner in winners]
    against = [winner["conclusion"] == "not explained by luck alone" for winner in winners]
    reached = real["winner"]["final"]
    return {
        "worlds": len(rows),
        "best": points(nets),
        "best_p": rare(nets, real["winner"]["net"]),
        "families": {
            name: {
                "best": points([row["families"][name] for row in rows]),
                "p": rare([row["families"][name] for row in rows], ratio),
            }
            for name, ratio in real["families"].items()
        },
        "winning_family": {
            name: sum(winner["family"] == name for winner in winners) for name in real["families"]
        },
        "final": points(finals),
        "final_p": None if reached is None else rare(finals, reached),
        "reality_alone": sum(winner["reality"] <= LEVEL for winner in winners),
        "against_luck_from_search": sum(winner["from_search"] for winner in winners),
        "against_luck": sum(against),
    }


def study(*, development: bool, workers: int, worlds: int | None, folder: Path) -> dict[str, Any]:
    """Run everything that is not done yet."""
    text = DESIGN.read_bytes()
    design = tomllib.loads(text.decode())
    base = design["development_base" if development else "main_base"]
    digest = hashlib.sha256(text).hexdigest()
    origin = provenance.collect()
    commit = (origin.commit or "none")[:12]
    if development:
        made_up(folder, base, design)
    markets = _load(folder, design["industries"])
    panel = panel_key(markets)
    kept = HERE / "runs" / f"industries-{base}-{digest[:12]}-{commit}-{panel[:12]}.jsonl"
    if development:
        kept = folder / kept.name
    else:
        if origin.modified:
            sys.exit("Commit everything first, so that the result belongs to a commit")
        if {market.origin.checksum for market in markets} != {design["checksum"]}:
            sys.exit("The library has changed its file since the design was made")
        for part in design["parts"]:
            path = ledger_path(folder, part)
            if path.exists() and not kept.exists():
                sys.exit(f"The final period was opened before, see {path}. It is new only once")
    count = worlds or design["worlds"]
    tasks = {
        f"{part}-{REAL}": Task(str(folder), part, REAL, base, panel) for part in design["parts"]
    } | {
        f"{part}-{kind}-{first}": Task(
            str(folder), part, kind, base, panel, first, min(first + CHUNK, count)
        )
        for first in range(0, count, CHUNK)
        for kind in WORLDS
        for part in design["parts"]
    }
    started = time.monotonic()
    found = run_all(job, list(tasks.items()), kept, workers, fits=fits)
    print(f"{(time.monotonic() - started) / 60:.1f} minutes")  # noqa: T201
    parts = {}
    for part in design["parts"]:
        [real] = _rows(found[f"{part}-{REAL}"])
        parts[part] = {REAL: real}
        for kind in WORLDS:
            rows = [
                row
                for first in range(0, count, CHUNK)
                for row in _rows(found[f"{part}-{kind}-{first}"])
            ]
            parts[part][kind] = summed_up(rows, real)
    return {
        "design": digest,
        "base": base,
        "source": "made up" if development else "Kenneth R. French data library",
        "origin": origin.model_dump(),
        "parts": parts,
    }


def _rows(result: object) -> list[dict[str, Any]]:
    assert isinstance(result, list)  # noqa: S101
    return result


def _span(low: float, high: float) -> str:
    return f"({low:.2f} to {high:.2f})"


def _share(hits: int, runs: int) -> str:
    low, high = interval(hits, runs)
    return f"{hits / runs:.1%} ({low:.1%} to {high:.1%})"


def shown(result: dict[str, Any]) -> str:
    """The result as Markdown."""
    lines = []
    for part, found in result["parts"].items():
        real, winner = found[REAL], found[REAL]["winner"]
        # Too few variants in a family have none.
        overfitting = "-" if winner["overfitting"] is None else f"{winner['overfitting']:.2f}"
        lines += [
            f"### {part}",
            "",
            "| | |",
            "|---|---|",
            f"| Winner | {winner['family']}, {winner['setting']}, in {winner['market']} |",
            f"| Sharpe ratio before costs | {winner['gross']:.2f} |",
            f"| after costs | {winner['net']:.2f} {_span(winner['net_low'], winner['net_high'])} |",
            f"| Best by luck of {winner['trials']} trials, worth "
            f"{winner['effective_trials']:.0f} | {winner['luck']:.2f} |",
            f"| Reality check | {winner['reality']:.4f} |",
            f"| Deflated Sharpe ratio | {winner['deflated']:.4f} |",
            f"| Probability of overfitting | {overfitting} |",
            f"| Final period | {winner['final']:.2f} "
            f"{_span(winner['final_low'], winner['final_high'])}, p = {winner['new_data']:.4f} |",
            f"| Holding the portfolio, search and final period | {winner['holding']:.2f}, "
            f"{winner['holding_final']:.2f} |",
            f"| **Verdict** | **{winner['conclusion']}** |",
            "",
            "| | Real | Permutation: 5 %, 50 %, 95 % | p | Bootstrap: 5 %, 50 %, 95 % | p |",
            "|---|---|---|---|---|---|",
        ]
        rows = [("Best of all", winner["net"], "best", "best_p")]
        worlds = [found[kind] for kind in WORLDS]
        for label, value, points, chance in [
            *rows,
            ("Final period", winner["final"], "final", "final_p"),
        ]:
            cells = [
                f"{', '.join(f'{x:.2f}' for x in world[points])} | {world[chance]:.3f}"
                for world in worlds
            ]
            lines.append(f"| {label} | {value:.2f} | {' | '.join(cells)} |")
        for name, value in real["families"].items():
            cells = [
                f"{', '.join(f'{x:.2f}' for x in world['families'][name]['best'])} | "
                f"{world['families'][name]['p']:.3f}"
                for world in worlds
            ]
            lines.append(f"| {name} | {value:.2f} | {' | '.join(cells)} |")
        lines += [
            "",
            "| Against luck | Reality check alone | Verdict, search | With final period |",
        ]
        lines += ["|---|---|---|---|"]
        lines += [
            f"| {kind}, {world['worlds']} worlds | "
            f"{_share(world['reality_alone'], world['worlds'])} | "
            f"{_share(world['against_luck_from_search'], world['worlds'])} | "
            f"{_share(world['against_luck'], world['worlds'])} |"
            for kind, world in zip(WORLDS, worlds, strict=True)
        ]
        lines += [
            "",
            "| Family | p-values | Setting | Portfolio | Before costs | After | Against luck |",
            "|---|---|---|---|---|---|---|",
        ]
        for name in real["families"]:
            mine = [cell for cell in real["cells"] if cell["family"] == name]
            best = max(mine, key=lambda cell: cell["net"])
            against = sum(cell["from_search"] for cell in mine)
            lines.append(
                f"| {name} | reality {best['reality']:.4f}, deflated {best['deflated']:.4f} | "
                f"{best['setting']} | {best['market']} | {best['gross']:.2f} | {best['net']:.2f} | "
                f"{against} of {len(mine)} |"
            )
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    """Run the study, or show what it found."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--development", action="store_true", help="made-up markets, nothing kept")
    parser.add_argument("--runs", type=int, help="worlds of each kind, with --development only")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    parser.add_argument("--data", type=Path, default=FOLDER, help="where the portfolios are")
    parser.add_argument("--show", action="store_true", help="print the kept result")
    given = parser.parse_args()
    if given.show:
        print(shown(json.loads(RESULT.read_text(encoding="utf-8"))))  # noqa: T201
        return
    if given.runs and not given.development:
        parser.error("The main run has the number of worlds of its design")
    if given.development:
        with tempfile.TemporaryDirectory() as folder:
            result = study(
                development=True, workers=given.workers, worlds=given.runs, folder=Path(folder)
            )
    else:
        result = study(development=False, workers=given.workers, worlds=None, folder=given.data)
        text = json.dumps(result, indent=1) + "\n"
        RESULT.write_text(text, encoding="utf-8", newline="\n")
    print(shown(result))  # noqa: T201


if __name__ == "__main__":
    main()
