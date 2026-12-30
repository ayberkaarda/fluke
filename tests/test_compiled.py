import os
import subprocess
import sys
from pathlib import Path

from numba.core import config

from fluke.compiled import BOUNDS_CHECKS, source_digest


def test_every_state_of_the_code_has_its_own_cache(tmp_path: Path) -> None:
    (tmp_path / "part").mkdir()
    (tmp_path / "a.py").write_text("x = 1")
    (tmp_path / "part/b.py").write_text("y = 1")
    first = source_digest(tmp_path)
    assert source_digest(tmp_path) == first
    (tmp_path / "part/b.py").write_text("y = 2")
    assert source_digest(tmp_path) != first


def test_bounds_checks_have_a_cache_of_their_own() -> None:
    folder = str(config.CACHE_DIR)  # type: ignore[attr-defined]
    assert "compiled-" in folder
    assert folder.endswith("-bounds") == BOUNDS_CHECKS


OUTSIDE = """
import numpy as np
from fluke.compiled import parallel_kernel, prange

@parallel_kernel
def outside(values, row):
    total = np.zeros(4)
    for i in prange(4):
        total[i] = values[row]
    return total

outside(np.zeros(3), 3)
"""


def test_bounds_checks_reach_into_parallel_loops(tmp_path: Path) -> None:
    """Otherwise the run with checks would prove nothing about the engine."""
    script = tmp_path / "outside.py"
    script.write_text(OUTSIDE)
    environment = os.environ | {"NUMBA_BOUNDSCHECK": "1"}
    result = subprocess.run(  # noqa: S603 - fixed program
        [sys.executable, str(script)],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "IndexError" in result.stderr
