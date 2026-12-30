"""The command line."""

import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Final

import typer
from pydantic import ValidationError

from fluke import __version__
from fluke.data import french, store, tables
from fluke.data.bars import FindingKind, Market
from fluke.data.checks import moment
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, hourly_with_holes
from fluke.data.synthetic import market as make_market
from fluke.engine import CostModel
from fluke.honesty.leakage import CUTS, LeakReport, Outcome, look_for_leaks
from fluke.honesty.ledger import Ledger
from fluke.honesty.verdict import Estimate, NoVerdict, Verdict, audit
from fluke.report import Report
from fluke.report import report as describe
from fluke.strategies.user import load_strategy

SHOWN: Final = 10
"""Findings that are printed one by one."""

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False)
data = typer.Typer(no_args_is_help=True, help="Make, fetch and check prices.")
app.add_typer(data, name="data")
forecast = typer.Typer(
    no_args_is_help=True,
    help="Compare models with simple baselines. This is not investment advice.",
)
app.add_typer(forecast, name="forecast")


def _show_version(wanted: bool) -> None:
    if wanted:
        typer.echo(f"fluke {__version__}")
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_show_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Test whether a trading strategy is skill or luck. This is not investment advice."""


Folder = Annotated[
    Path, typer.Option(help="Where the prices are kept. Not inside of a Git repository.")
]
FOLDER: Final = Path(typer.get_app_dir("fluke", roaming=False)) / "data"


def _report(market: Market) -> None:
    """Print what is known about a market, but no price."""
    bars = market.bars
    first, last = moment(bars.time[0]), moment(bars.time[-1])
    typer.echo(f"{market.name}: {len(bars)} bars from {first:%Y-%m-%d} to {last:%Y-%m-%d}")
    for kind, count in sorted(Counter(finding.kind for finding in market.findings).items()):
        typer.echo(f"  {kind}: {count}")
    # Holidays are many and dull. The file has all of them.
    striking = [f for f in market.findings if f.kind is not FindingKind.MISSING_DAYS]
    for finding in striking[:SHOWN]:
        typer.echo(f"  {finding.time:%Y-%m-%d %H:%M} {finding.kind}: {finding.detail}")
    if len(striking) > SHOWN:
        typer.echo(f"  and {len(striking) - SHOWN} more")


def _keep(market: Market, folder: Path) -> None:
    path = folder / f"{market.name}.parquet"
    replaced = path.exists()
    store.save(market, path)
    _report(market)
    typer.echo(f"  kept as {path}" + (", which replaced an older file" if replaced else ""))


def _fail(error: Exception) -> typer.Exit:
    typer.echo(f"Error: {error}", err=True)
    return typer.Exit(1)


@data.command("french")
def data_french(
    industries: Annotated[int, typer.Option(help="5, 10, 12, 17, 30, 38, 48 or 49.")] = 10,
    accept_terms: Annotated[
        bool, typer.Option("--accept-terms", help="You have read the terms of the library.")
    ] = False,
    folder: Folder = FOLDER,
) -> None:
    """Download daily returns of US industries from the library of Kenneth R. French.

    They are for this computer only. The library allows statistics, charts and figures and forbids
    to pass the data on.
    """
    if not accept_terms:
        typer.echo(f"Read the terms first: {french.TERMS}\nThen add --accept-terms.", err=True)
        raise typer.Exit(2)
    try:
        for market in french.download(industries, datetime.now(UTC)):
            _keep(market, folder)
    except ValueError as error:
        raise _fail(error) from error


@data.command("csv")
def data_csv(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    folder: Folder = FOLDER,
) -> None:
    """Check a CSV file with prices of your own and keep it for later.

    It needs a header with `time` or `date` and `close`; `open`, `high`, `low` and `volume` are
    used if they are there. Nothing is sent anywhere.
    """
    try:
        _keep(tables.read_csv(file), folder)
    except (ValueError, OSError) as error:
        raise _fail(error) from error


@data.command("synthetic")
def data_synthetic(
    weather: Annotated[Weather, typer.Option(help="How the size of the moves changes.")],
    bars: Annotated[int, typer.Option(help="Number of bars.")] = 2520,
    seed: Annotated[int, typer.Option(help="The same seed gives the same market.")] = 0,
    signal: Annotated[SignalKind | None, typer.Option(help="Plant a signal.")] = None,
    signal_bars: Annotated[
        int | None,
        typer.Option(help="How far momentum looks back or a period lasts: 20, but 1 if hidden."),
    ] = None,
    sharpe: Annotated[float, typer.Option(help="Annual Sharpe ratio of the signal.")] = 1.0,
    folder: Folder = FOLDER,
) -> None:
    """Make a market whose true answer is known."""
    try:
        length = signal_bars or (1 if signal is SignalKind.HIDDEN else 20)
        planted = None if signal is None else PlantedSignal(kind=signal, bars=length, sharpe=sharpe)
        _keep(make_market(World(weather=weather, bars=bars, seed=seed, signal=planted)), folder)
    except ValidationError as error:
        problem = error.errors()[0]
        name = ".".join(map(str, problem["loc"]))
        raise _fail(ValueError(f"{name}: {problem['msg']}")) from error
    except ValueError as error:
        raise _fail(error) from error


@data.command("show")
def data_show(file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)]) -> None:
    """Show what is known about prices that were kept."""
    try:
        _report(store.load(file))
    except ValueError as error:
        raise _fail(error) from error


@app.command("check")
def check(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    market: Annotated[
        Path | None,
        typer.Option(exists=True, dir_okay=False, help="Prices that `fluke data` kept."),
    ] = None,
    cuts: Annotated[
        int, typer.Option(min=1, help="Places at which the future is taken away.")
    ] = CUTS,
    seed: Annotated[int, typer.Option(min=0, help="Of the invented futures.")] = 0,
) -> None:
    """Look for signals that use the future, in a strategy of your own.

    This RUNS THE PYTHON FILE WITH ALL YOUR RIGHTS. There is no sandbox, so check no file that you
    would not start yourself.

    The file defines `signal(bars)`, which returns one number from -1 to 1 for each bar, or an
    object `strategy` with several variants. `bars` has time, open, high, low, close and volume.
    Without --market, three synthetic markets are used: two with daily bars, and one with hourly
    bars, missing hours and holes in the volume. If your rule needs anything else, such as minutes
    or holes in the prices, give it a market that has it.

    Nothing found is no proof: see docs/methods/leakage.md for what cannot be found. No result of
    the strategy is computed or shown. The exit code is 0 if nothing was found, 3 if the strategy
    fails the check, 1 if it could not be checked, and 2 if an option is wrong.
    """
    outcomes = set()
    try:
        strategy = load_strategy(file)
        given = None if market is None else [store.load(market)]
    except ValueError as error:
        raise _fail(error) from error

    def look(prices: Market) -> None:
        report = look_for_leaks(
            strategy, prices.bars, cuts=cuts, seed=seed, fresh=lambda: load_strategy(file)
        )
        _show_report(prices.name, report)
        outcomes.add(report.outcome)

    # A strategy that fails in one market may still leak in the next one.
    for prices in given or _daily_markets():
        try:
            look(prices)
        except ValueError as error:
            typer.echo(f"Error: {prices.name}: {error}", err=True)
            outcomes.add(Outcome.UNCHECKABLE)
    if given is None:
        try:
            look(hourly_with_holes(1500, 2))
        except ValueError as error:
            typer.echo(f"Your rule does not work with holes in the volume: {error}")
            try:
                look(hourly_with_holes(1500, 2, holes=False))
            except ValueError as again:
                typer.echo(f"Error: {again}", err=True)
                outcomes.add(Outcome.UNCHECKABLE)
    if outcomes & {Outcome.LEAK, Outcome.UNREPEATABLE}:
        raise typer.Exit(3)
    if Outcome.UNCHECKABLE in outcomes:
        raise typer.Exit(1)


def _daily_markets() -> list[Market]:
    return [
        make_market(World(weather=weather, bars=1500, seed=seed))
        for seed, weather in enumerate((Weather.CLUSTERS, Weather.HEAVY_TAILS))
    ]


def _show_report(market: str, report: LeakReport) -> None:
    typer.echo(f"{market}: {report.outcome}")
    typer.echo(
        f"  {report.variants} variants over {report.bars} bars, {report.runs} runs, "
        f"{report.changes} changes of the signal"
    )
    if report.failed or report.invalid:
        typer.echo(
            f"  runs that show nothing: {report.failed} failed and {report.invalid} gave no valid "
            "signals"
        )
        typer.echo(f"  the first one: {report.problem}")
    if report.outcome is Outcome.UNCHECKABLE:
        typer.echo("  That is too many. Where a rule cannot work yet, it should return 0")
    if report.unrepeatable:
        typer.echo(
            f"  {report.unrepeatable} variants gave other signals for the same bars, so nothing "
            "can be said about them"
        )
    for title, leak in (("first", report.first), ("largest", report.largest)):
        if leak is not None:
            typer.echo(
                f"  {title}: the signal of variant {leak.variant} at bar {leak.bar} changes by "
                f"{leak.size:.3g} with the bars from {leak.known} on ({leak.method})"
            )
    if report.outcome is Outcome.LEAK:
        typer.echo(
            "  If a value of the rule lies exactly at its threshold, rounding alone can do this. "
            "Round the\n  value to 9 digits before the comparison and check again: a rule that "
            "really looks ahead\n  still does"
        )
    if report.changes == 0:
        typer.echo("  The signal never changes in this market, so the check says little")


@app.command("run")
def run(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    market: Annotated[
        Path, typer.Option(exists=True, dir_okay=False, help="Prices that `fluke data` kept.")
    ],
    ledger: Annotated[
        Path, typer.Option(dir_okay=False, help="The ledger of the study. Made if it is missing.")
    ],
    fee: Annotated[float, typer.Option(help="Part of the traded amount, for example 0.001.")],
    spread: Annotated[float, typer.Option(help="Between bid and ask, as such a part.")],
    slippage: Annotated[float, typer.Option(help="Multiple of the usual size of a move.")],
    final: Annotated[
        Path | None,
        typer.Option(
            exists=True, dir_okay=False, help="The same prices with later bars, for the end."
        ),
    ] = None,
    seed: Annotated[int, typer.Option(min=0)] = 0,
    json: Annotated[bool, typer.Option("--json", help="Print everything as JSON.")] = False,
    kept: Annotated[
        Path | None,
        typer.Option("--report", help="Write a new file for `fluke report`, without any price."),
    ] = None,
) -> None:
    """Test all variants of your strategy and judge the best one: luck, or more than that?

    This RUNS THE PYTHON FILE WITH ALL YOUR RIGHTS. There is no sandbox. See `fluke check` for
    what the file has to define.

    Use the same ledger for everything you try for the same question. The final prices are opened
    only if a verdict is possible, and they are new only once. This is not investment advice.
    """
    try:
        if kept is not None and (kept.exists() or not kept.parent.is_dir()):
            # Known before the final period is opened, which happens only once.
            raise ValueError(f"{kept} is there already, or its folder is missing")
        costs = CostModel(fee=fee, spread=spread, slippage=slippage)
        prices = store.load(market)
        later = None if final is None else store.load(final)
        study = _opened(ledger)
        verdict = audit(
            prices,
            load_strategy(file),
            costs,
            study,
            final=later,
            seed=seed,
            fresh=lambda: load_strategy(file),
        )
    except ValidationError as error:
        problem = error.errors()[0]
        name = ".".join(map(str, problem["loc"]))
        raise _fail(ValueError(f"{name}: {problem['msg']}")) from error
    except ValueError as error:
        raise _fail(error) from error
    typer.echo(verdict.model_dump_json(indent=2) if json else _told(verdict))
    if kept is not None:
        try:
            describe(prices, verdict, seed).write(kept)
        except OSError as error:
            raise _fail(error) from error


@app.command("report")
def report(
    file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    json: Annotated[bool, typer.Option("--json", help="Print the checked file as JSON.")] = False,
) -> None:
    """Show a report that `fluke run --report` wrote, with all that is needed to repeat it.

    A file whose verdict does not follow from its own numbers is refused. That finds mistakes. It
    is no proof of where the numbers come from. This is not investment advice.
    """
    try:
        found = Report.read(file)
    except (ValueError, OSError) as error:
        raise _fail(error) from error
    text = found.model_dump_json(indent=2) if json else _described(found)
    # The file may be from anybody, and a terminal obeys some characters.
    typer.echo("".join(c if c.isprintable() or c == "\n" else "?" for c in text))


def _described(found: Report) -> str:
    market, verdict, origin = found.market, found.verdict, found.origin
    lines = [
        f"Market: {market.name}" + (" (synthetic)" if market.synthetic else ""),
        f"  {market.bars} bars from {market.first:%Y-%m-%d} to {market.last:%Y-%m-%d}, "
        f"{market.bars_per_year:g} in a year",
        _told(verdict),
    ]
    if not isinstance(verdict, NoVerdict):
        costs = verdict.costs
        lines.append(
            f"Costs: fee {costs.fee:g}, spread {costs.spread:g}, slippage {costs.slippage:g}"
        )
        opened = "never opened"
        if verdict.final_opened is not None:
            opened = f"last opened on {verdict.final_opened:%Y-%m-%d %H:%M} UTC"
        if verdict.final_openings_before:
            opened += f", NOT FOR THE FIRST TIME: {verdict.final_openings_before} times before"
        if verdict.final_known:
            opened += f", {verdict.final_known:.0%} of its bars had been used before"
        lines.append(f"Final period: {opened}")
    lines += [
        f"Seed {found.seed}, commit {origin.commit or 'unknown'}"
        + (" with changed files" if origin.modified else ""),
        f"{origin.system}, Python {origin.python}, "
        + ", ".join(f"{name} {version}" for name, version in origin.packages.items()),
    ]
    return "\n".join(lines)


def _told(verdict: Verdict) -> str:
    def number(estimate: Estimate | None) -> str:
        if estimate is None:
            return "unknown"
        return f"{estimate.value:.2f} ({estimate.low:.2f} to {estimate.high:.2f})"

    if isinstance(verdict, NoVerdict):
        lines = [f"No verdict: {verdict.reason}", f"  {verdict.detail}"]
    else:
        lines = [
            f"Verdict: {verdict.conclusion}",
            f"  variant {verdict.variant} of {verdict.strategy}, {verdict.returns} returns, "
            f"{verdict.trials} trials in the study",
        ]
    if verdict.steps:
        lines.append("Annual Sharpe ratio, with an interval of 90 % that ignores the selection:")
    for step in verdict.steps:
        lines.append(f"  {step.name}: {number(step.before)} -> {number(step.after)}")
        lines.append(f"    {step.says}")
    if not isinstance(verdict, NoVerdict):
        lines.append("Methods, where at most 0.05 speaks against luck:")
        lines += [
            f"  {method.name}: {method.value:.3g}" + ("" if method.decides else ", does not decide")
            for method in verdict.methods
        ]
        if verdict.disagreement:
            lines.append("  The methods disagree.")
    return "\n".join(lines)


Prices = Annotated[
    Path, typer.Option(exists=True, dir_okay=False, help="Prices that `fluke data` kept.")
]
Book = Annotated[
    Path, typer.Option(dir_okay=False, help="The ledger of the study. Made if it is missing.")
]


@forecast.command("volatility")
def forecast_sizes(market: Prices, ledger: Book) -> None:
    """Forecast how far prices move over the next 5 bars, and say how often the ranges held.

    The forecasts are written to the ledger. Use one that is not for strategies, as a forecast of
    volatility counts there as a trial without a result.
    """
    from fluke.models import forecast_volatility  # noqa: PLC0415 - loads libraries others need not

    try:
        prices = store.load(market)
        report = forecast_volatility(prices, _opened(ledger))
    except ValueError as error:
        raise _fail(error) from error
    judged = report.judged
    typer.echo(f"{prices.name}: {judged.stop - judged.start} judged bars, {report.trials} trials")
    typer.echo("Loss against the mean of the past (below 0 is better), and what 90 % ranges held:")
    held = report.held(report.reach)[:, report.levels.index(0.9)].mean(axis=1)
    losses = report.losses[:, judged].mean(axis=1)
    for model, loss, part in zip(report.models, losses - losses[0], held, strict=True):
        typer.echo(f"  {model}: {loss:+.4f}, {part:.1%}")
    typer.echo("Ranges of the boosted trees for the move over the 5 bars after the last one:")
    for level, reach in zip(report.levels, report.reach[-1, :, -1], strict=True):
        typer.echo(f"  {level:.0%}: up to {reach:.2%} to each side")


@forecast.command("direction")
def forecast_ways(
    market: Prices,
    ledger: Book,
    fee: Annotated[float, typer.Option(help="Part of the traded amount, for example 0.001.")],
    spread: Annotated[float, typer.Option(help="Between bid and ask, as such a part.")],
    slippage: Annotated[float, typer.Option(help="Multiple of the usual size of a move.")],
) -> None:
    """Forecast whether the next bar goes up or down, and count how often that was right.

    Every way to answer is a trial in the ledger. Expect about 50 %: in most markets the direction
    can hardly be forecast.
    """
    from fluke.models import forecast_direction  # noqa: PLC0415 - loads libraries others need not

    try:
        costs = CostModel(fee=fee, spread=spread, slippage=slippage)
        prices = store.load(market)
        report = forecast_direction(prices, costs, _opened(ledger))
    except ValueError as error:
        raise _fail(error) from error
    judged = report.judged
    count = judged.stop - judged.start
    typer.echo(f"{prices.name}: {count} judged bars, {report.results.trials} trials")
    typer.echo(
        "Right answers among those for bars that moved, and the share of all judged bars with"
    )
    typer.echo("an answer. The last word is what it says about the bar after the last one:")
    words = {1: "up", -1: "down", 0: "no opinion"}
    for answer, right, answered, last in zip(
        report.answers, report.right(), report.answered(), report.signals[:, -1], strict=True
    ):
        told = f"{right:.1%} right, {answered:.1%} answered" if answered else "never answered"
        typer.echo(f"  {answer}: {told}, {words[int(last)]}")
    if report.chance is not None:
        low, high = (float(end[-1]) for end in report.chance)
        typer.echo(
            f"Chance of a rise after the boosted trees, if the price moves: {low:.0%} to {high:.0%}"
        )


def _opened(ledger: Path) -> Ledger:
    return Ledger(ledger) if ledger.exists() else Ledger.new(ledger)


@app.command("bench")
def bench(
    variants: Annotated[int, typer.Option(min=1)] = 10_000,
    bars: Annotated[int, typer.Option(min=100)] = 50_000,
    threads: Annotated[int, typer.Option(min=1)] = min(12, os.cpu_count() or 1),
    repeats: Annotated[int, typer.Option(min=1)] = 5,
) -> None:
    """Measure the speed of the engine and print it as JSON."""
    from fluke.bench import engine_speed  # noqa: PLC0415 - compiles code that others do not need

    typer.echo(engine_speed(variants, bars, threads, repeats).model_dump_json(indent=2))
