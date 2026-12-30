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
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World
from fluke.data.synthetic import market as make_market

SHOWN: Final = 10
"""Findings that are printed one by one."""

app = typer.Typer(no_args_is_help=True, add_completion=False, pretty_exceptions_show_locals=False)
data = typer.Typer(no_args_is_help=True, help="Make, fetch and check prices.")
app.add_typer(data, name="data")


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
