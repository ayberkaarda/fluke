"""Long calculations that stay out of the way.

They run below normal priority, pause while a game runs, and can be stopped at any time: what is
finished is kept, and the next start goes on from there.
"""

import ctypes
import json
import multiprocessing
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from multiprocessing.synchronize import Event
from pathlib import Path
from typing import Final

GAMES: Final = (
    "valorant",
    "cs2.exe",
    "leagueclient",
    "league of legends",
    "fortniteclient",
    "r5apex",
    "rocketleague",
    "gta5",
    "overwatch",
    "dota2",
    "minecraft",
    "javaw",
    "robloxplayer",
    "eldenring",
    "cyberpunk2077",
    "rainbowsix",
    "tslgame",
    "cod.exe",
    "fc26",
)
"""How the names of the programs start. The variable FLUKE_PAUSE_FOR adds more, with commas."""
POLL_SECONDS: Final = 5.0

_paused: Event | None = None


def running_game() -> str | None:
    """The first of the known games among the running programs."""
    more = os.environ.get("FLUKE_PAUSE_FOR", "").lower().split(",")
    wanted = GAMES + tuple(name.strip() for name in more if name.strip())
    return next((name for name in _programs() if name.startswith(wanted)), None)


def _programs() -> list[str]:
    if sys.platform == "win32":
        found = subprocess.run(
            ["tasklist", "/fo", "csv", "/nh"],  # noqa: S607 - part of Windows
            capture_output=True,
            check=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        lines = found.stdout.decode(errors="replace").lower().splitlines()
        return [line.split('","')[0].strip('"') for line in lines]
    else:  # noqa: RET505 - the type checker looks at one of the two systems only
        names = []
        for file in Path("/proc").glob("[0-9]*/comm"):
            try:
                names.append(file.read_text().strip().lower())
            except OSError:
                continue
        return names


def run_all[J](
    work: Callable[[J], object],
    jobs: Sequence[tuple[str, J]],
    output: Path,
    workers: int,
    *,
    fits: Callable[[J, object], bool],
) -> dict[str, object]:
    """Do every job that has no result in the file yet, and return all results by name.

    `work` calls `wait_if_paused` now and then. `fits` says whether a result in the file is
    complete and belongs to the job. If not, the job is done again.
    """
    given = dict(jobs)
    if len(given) != len(jobs):
        raise ValueError("Two jobs have the same name")
    done: dict[str, object] = {}
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        for line in output.read_text(encoding="utf-8").splitlines():
            try:
                name, result = json.loads(line)
            except (ValueError, TypeError):
                continue  # The last line, if the program was stopped while it wrote.
            if isinstance(name, str) and name in given and fits(given[name], result):
                done[name] = result
        # The old file stays until the new one is complete on the disk.
        repaired = output.with_suffix(".new")
        with repaired.open("w", encoding="utf-8") as file:
            file.write("".join(_line(*item) for item in done.items()))
            file.flush()
            os.fsync(file.fileno())
        repaired.replace(output)
    left = [(name, job) for name, job in jobs if name not in done]
    print(f"{len(jobs) - len(left)} of {len(jobs)} jobs are done", flush=True)  # noqa: T201
    # Set before the workers start, because the libraries read it when they are loaded.
    for name in ("NUMBA_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[name] = "1"
    context = multiprocessing.get_context("spawn")
    paused, over = context.Event(), threading.Event()
    watcher = threading.Thread(target=_watch, args=(paused, over), daemon=True)
    watcher.start()
    started = time.monotonic()
    try:
        with (
            ProcessPoolExecutor(workers, context, _prepare, (paused,)) as pool,
            output.open("a", encoding="utf-8") as file,
        ):
            waiting = {pool.submit(work, job): name for name, job in left}
            for count, future in enumerate(as_completed(waiting), 1):
                name, result = waiting[future], future.result()
                if not fits(given[name], result):
                    raise ValueError(f"The result of {name} does not fit its job")
                done[name] = result
                file.write(_line(name, result))
                file.flush()
                if count % 50 == 0 or count == len(left):
                    minutes = (time.monotonic() - started) / 60
                    print(f"{count} of {len(left)} in {minutes:.1f} min", flush=True)  # noqa: T201
    finally:
        over.set()
        watcher.join()
    return done


def wait_if_paused() -> None:
    """Sleep as long as a game runs."""
    while _paused is not None and _paused.is_set():
        time.sleep(1)


def _line(name: str, result: object) -> str:
    return json.dumps([name, result]) + "\n"


def _prepare(paused: Event) -> None:
    global _paused  # noqa: PLW0603 - the only way to give something to a worker
    _paused = paused
    if sys.platform == "win32":
        below_normal = 0x4000
        kernel32 = ctypes.windll.kernel32
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        kernel32.SetPriorityClass(ctypes.c_void_p(kernel32.GetCurrentProcess()), below_normal)
    else:
        os.nice(10)


def _watch(paused: Event, over: threading.Event) -> None:
    while True:
        game = running_game()
        if game is None and paused.is_set():
            paused.clear()
            print("the game is over, going on", flush=True)  # noqa: T201
        elif game is not None and not paused.is_set():
            paused.set()
            print(f"{game} runs, waiting", flush=True)  # noqa: T201
        if over.wait(POLL_SECONDS):
            return
