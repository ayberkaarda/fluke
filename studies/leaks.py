"""How often the detector is right about the strategies in `tests/leaks.py`.

    uv run python -m studies.leaks [folder with markets that `fluke data` kept]

It takes a few minutes on six cores. The real series are used on this computer only, and nothing
but counts is printed.
"""

import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from fluke import provenance
from fluke.data import store
from fluke.data.synthetic import Weather, World, hourly_with_holes, market
from fluke.honesty.leakage import Outcome, look_for_leaks
from fluke.strategies import SingleRule
from tests.leaks import CLEAN, LEAKING

BARS = 1500
SEEDS = range(300, 320)
"""The tests use other ones."""
NEEDS_MORE_THAN_CLOSES = {"next high", "heavy volume", "last known volume"}


HOURLY = "hourly"


def look(job: tuple[str, Weather | Path | str, int]) -> tuple[str, str, Outcome]:
    """Run the detector once."""
    name, where, seed = job
    if isinstance(where, Path):
        kind, bars = "real", store.load(where).bars[-BARS:]
    elif where == HOURLY:
        kind, bars = "hourly", hourly_with_holes(BARS, seed).bars
    else:
        kind, bars = "synthetic", market(World(weather=Weather(where), bars=BARS, seed=seed)).bars
    rule = (LEAKING | CLEAN)[name]()
    return name, kind, look_for_leaks(SingleRule(rule, name), bars).outcome


def main() -> None:
    """Print a table of outcomes, and every wrong one by name."""
    names = [*LEAKING, *CLEAN]
    jobs: list[tuple[str, Weather | Path | str, int]] = [
        (name, where, seed) for name in names for where in (*Weather, HOURLY) for seed in SEEDS
    ]
    if len(sys.argv) > 1:
        files = sorted(Path(sys.argv[1]).glob("*.parquet"))[::5]
        jobs += [(n, file, 0) for n in names if n not in NEEDS_MORE_THAN_CLOSES for file in files]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(look, jobs, chunksize=8))
    table = Counter(
        ("leaking" if name in LEAKING else "clean", kind, str(outcome))
        for name, kind, outcome in results
    )
    wrong = Counter(
        (name, kind, str(out))
        for name, kind, out in results
        if out is not (Outcome.LEAK if name in LEAKING else Outcome.NOTHING_FOUND)
    )
    print(provenance.collect().model_dump_json(indent=2))  # noqa: T201
    for row, count in sorted(table.items()):
        print(*row, count)  # noqa: T201
    print("wrong:", dict(wrong))  # noqa: T201


if __name__ == "__main__":
    main()
