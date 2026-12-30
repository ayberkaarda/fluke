"""Keeps markets as Parquet files on this computer."""

import json
import os
import tempfile
from pathlib import Path
from typing import Final

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import TypeAdapter

from fluke.data.bars import COLUMNS, Bars, DataError, Finding, Market, Origin, Truth

FORMAT: Final = "1"
FINDINGS: Final = TypeAdapter(tuple[Finding, ...])


class PlaceError(ValueError):
    """Prices must not be stored here."""


def save(market: Market, path: Path) -> None:
    """Write a market. Prices of a real market are refused inside of a Git repository."""
    if not market.origin.synthetic and _in_repository(path):
        raise PlaceError(
            f"{path} is inside of a Git repository. Prices of real markets must not get into one"
        )
    bars, truth = market.bars, market.truth
    columns = {"time": pa.array(bars.time, pa.timestamp("us", "UTC"))}
    columns |= {name: pa.array(getattr(bars, name)) for name in COLUMNS}
    if truth is not None and truth.signal is not None:
        columns["planted_signal"] = pa.array(truth.signal)
    facts = {
        "format": FORMAT,
        "name": market.name,
        "bars_per_year": repr(market.bars_per_year),
        "origin": market.origin.model_dump_json(),
        "findings": FINDINGS.dump_json(market.findings).decode(),
    }
    if truth is not None:
        facts["truth"] = json.dumps({"description": truth.description, "sharpe": truth.sharpe})
    path.parent.mkdir(parents=True, exist_ok=True)
    # A new name, so that nothing that lies there already is followed or overwritten.
    handle, name = tempfile.mkstemp(suffix=".unfinished", dir=path.parent)
    os.close(handle)
    unfinished = Path(name)
    try:
        pq.write_table(pa.table(columns).replace_schema_metadata(facts), unfinished)
        unfinished.replace(path)
    finally:
        unfinished.unlink(missing_ok=True)


def load(path: Path) -> Market:
    """Read a market that `save` wrote."""
    try:
        table = pq.read_table(path)
    except pa.ArrowInvalid as error:
        raise DataError(f"{path} is not a Parquet file") from error
    facts = {key.decode(): value.decode() for key, value in (table.schema.metadata or {}).items()}
    if facts.get("format") != FORMAT:
        raise DataError(f"{path} was not written by this version of Fluke")
    values = {name: table[name].to_numpy() for name in table.column_names}
    signal = values.pop("planted_signal", None)
    known = json.loads(facts["truth"]) if "truth" in facts else None
    time = values.pop("time").astype("datetime64[us]")
    return Market(
        name=facts["name"],
        bars=Bars(time, *(np.asarray(values[name]) for name in COLUMNS)),
        bars_per_year=float(facts["bars_per_year"]),
        origin=Origin.model_validate_json(facts["origin"]),
        findings=FINDINGS.validate_json(facts["findings"]),
        truth=None if known is None else Truth(known["description"], known["sharpe"], signal),
    )


def _in_repository(path: Path) -> bool:
    """Whether the file or, if there is a link in its place, what it points to is in one."""
    places = (path.parent.resolve() / path.name, path.resolve())
    return any((folder / ".git").exists() for place in places for folder in place.parents)
