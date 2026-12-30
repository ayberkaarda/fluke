"""Typed access to the Numba compiler.

Fast-math stays off everywhere: it would let the compiler reorder sums, and results would then
differ from the TypeScript engine and between machines.
"""

import hashlib
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import cast

import numba
import numpy as np
from numba.core import config as numba_config
from numpy.typing import NDArray

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Flags = NDArray[np.bool_]

prange = numba.prange

BOUNDS_CHECKS = bool(numba_config.BOUNDSCHECK)  # type: ignore[attr-defined]
"""Whether the environment variable NUMBA_BOUNDSCHECK asks for them."""


def source_digest(package: Path) -> str:
    """A short name for the present state of the source code."""
    digest = hashlib.sha256()
    for file in sorted(package.rglob("*.py")):
        digest.update(file.relative_to(package).as_posix().encode())
        digest.update(file.read_bytes())
    return digest.hexdigest()[:16]


if "NUMBA_CACHE_DIR" not in os.environ:
    # Numba only notices changes in the file of a function, not in functions that it calls from
    # other files, and it does not notice that bounds checks were switched on. Each state of the
    # code gets its own cache, with and without the checks.
    _package = Path(__file__).parent
    _checks = "-bounds" if BOUNDS_CHECKS else ""
    _cache = _package / "__pycache__" / f"compiled-{source_digest(_package)}{_checks}"
    numba_config.CACHE_DIR = str(_cache)  # type: ignore[attr-defined]


def kernel[F: Callable[..., object]](function: F) -> F:
    """Compile a function for one thread."""
    return cast("F", numba.njit(cache=True, error_model="numpy")(function))


def parallel_kernel[F: Callable[..., object]](function: F) -> F:
    """Compile a function whose `prange` loops use all threads.

    With bounds checks on, the loops run in one thread. Numba loses an error that happens inside
    of a parallel loop, so the checks would find nothing there.
    """
    parallel = not BOUNDS_CHECKS
    return cast("F", numba.njit(cache=True, error_model="numpy", parallel=parallel)(function))


@contextmanager
def thread_limit(threads: int | None) -> Iterator[None]:
    """Use this many threads inside the block, or as many as before for None."""
    before = numba.get_num_threads()
    numba.set_num_threads(before if threads is None else threads)
    try:
        yield
    finally:
        numba.set_num_threads(before)
