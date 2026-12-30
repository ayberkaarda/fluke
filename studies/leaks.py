"""How often the detector is right about the strategies in `tests/leaks.py`.

    uv run python -m studies.leaks [folder with markets that `fluke data` kept]

It takes a few minutes on six cores, waits while a game runs and can be stopped and started again.
The real series are used on this computer only, and nothing
but counts is printed.
"""

import argparse
import os
import tempfile
from collections import Counter
from pathlib import Path
from typing import Final

from fluke import provenance
from fluke.data import store
from fluke.data.synthetic import Weather, World, hourly_with_holes, market
from fluke.honesty.leakage import Outcome, look_for_leaks
from fluke.strategies import SingleRule
from studies.runner import run_all, wait_if_paused
from tests.leaks import CLEAN, LEAKING

BARS = 1500
RUNS: Final = Path(__file__).parent / "runs"
SEEDS = range(300, 320)
"""The tests use other ones."""
NEEDS_MORE_THAN_CLOSES = {"next high", "heavy volume", "last known volume"}


HOURLY = "hourly"

type Job = tuple[str, Weather | Path | str, int]


def look(job: Job) -> tuple[str, str, str]:
    """Run the detector once."""
    wait_if_paused()
    name, where, seed = job
    if isinstance(where, Path):
        kind, bars = "real", store.load(where).bars[-BARS:]
    elif where == HOURLY:
        kind, bars = "hourly", hourly_with_holes(BARS, seed).bars
    else:
        kind, bars = "synthetic", market(World(weather=Weather(where), bars=BARS, seed=seed)).bars
    rule = (LEAKING | CLEAN)[name]()
    return name, kind, str(look_for_leaks(SingleRule(rule, name), bars).outcome)


def fits(job: Job, result: object) -> bool:
    """Whether this is the outcome of the job."""
    match result:
        case [name, str(), outcome]:
            return bool(name == job[0] and outcome in list(Outcome))
    return False


def main() -> None:
    """Print a table of outcomes, and every wrong one by name."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", help="real markets that `fluke data` kept")
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    given = parser.parse_args()
    names = [*LEAKING, *CLEAN]
    jobs: list[Job] = [
        (name, where, seed) for name in names for where in (*Weather, HOURLY) for seed in SEEDS
    ]
    if given.folder:
        files = sorted(given.folder.glob("*.parquet"))[::5]
        jobs += [(n, file, 0) for n in names if n not in NEEDS_MORE_THAN_CLOSES for file in files]
    origin = provenance.collect()
    with tempfile.TemporaryDirectory() as folder:
        # Only results of a commit can be told from those of other code later.
        place = Path(folder) if origin.modified or not origin.commit else RUNS
        kept = place / f"leaks-{(origin.commit or 'none')[:12]}.jsonl"
        found = run_all(
            look, [(f"{n}|{w}|{s}", (n, w, s)) for n, w, s in jobs], kept, given.workers, fits=fits
        )
    results = [tuple(map(str, row)) for row in found.values() if isinstance(row, list | tuple)]
    table = Counter(
        ("leaking" if name in LEAKING else "clean", kind, outcome)
        for name, kind, outcome in results
    )
    wrong = Counter(
        (name, kind, out)
        for name, kind, out in results
        if out != (Outcome.LEAK if name in LEAKING else Outcome.NOTHING_FOUND)
    )
    print(origin.model_dump_json(indent=2))  # noqa: T201
    for row, count in sorted(table.items()):
        print(*row, count)  # noqa: T201
    print("wrong:", dict(wrong))  # noqa: T201


if __name__ == "__main__":
    main()
