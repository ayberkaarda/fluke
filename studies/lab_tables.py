"""Writes the table behind the normal random numbers of the lab.

uv run python -m studies.lab_tables

NumPy draws normal numbers with 256 layers (Marsaglia and Tsang, 2000). To get the same numbers from
the same seed, the lab needs the width of each layer and the part of it that lies inside of the
curve. Both are measured here by handing NumPy chosen bits, and are not copied from its source.
"""

import ctypes
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Final

import numpy as np

FILE: Final = Path(__file__).parent.parent / "lab/src/engine/normal-tables.ts"
LAYERS: Final = 256
MOST: Final = 2**52
HEAD: Final = """\
// Made by `uv run python -m studies.lab_tables`. Do not edit it.
/** Of the layers of the normal distribution: the width of one step, of 2^52. */
export const WIDTHS: readonly number[] = [
"""
MIDDLE: Final = """\
];
/** The number of steps that lie inside of the curve for certain. */
export const STEPS: readonly number[] = [
"""

_Next64 = ctypes.CFUNCTYPE(ctypes.c_uint64, ctypes.c_void_p)
_Next32 = ctypes.CFUNCTYPE(ctypes.c_uint32, ctypes.c_void_p)
_NextDouble = ctypes.CFUNCTYPE(ctypes.c_double, ctypes.c_void_p)


class _Functions(ctypes.Structure):
    """`bitgen_t` of NumPy, the documented interface for other sources of random bits."""

    _fields_ = (
        ("state", ctypes.c_void_p),
        ("next_uint64", _Next64),
        ("next_uint32", _Next32),
        ("next_double", _NextDouble),
        ("next_raw", _Next64),
    )


class ChosenBits:
    """A source of random bits that begins with chosen ones, goes on with 0, and counts."""

    def __init__(self) -> None:
        self.bits = 0
        self.asked = 0
        self.lock = threading.Lock()

        def draw(_: int | None) -> int:
            self.asked += 1
            return self.bits if self.asked == 1 else 0

        def half(_: int | None) -> float:
            self.asked += 1
            return 0.5

        whole = _Next64(draw)
        self._functions = _Functions(None, whole, _Next32(lambda _: 0), _NextDouble(half), whole)
        new: Callable[..., object] = ctypes.pythonapi.PyCapsule_New
        new.restype = ctypes.py_object  # type: ignore[attr-defined]
        new.argtypes = (  # type: ignore[attr-defined]
            ctypes.c_void_p,
            ctypes.c_char_p,
            ctypes.c_void_p,
        )
        self.capsule = new(ctypes.addressof(self._functions), b"BitGenerator", None)


def tables() -> tuple[list[float], list[int]]:
    """The width of a step in each layer, and how many of them need no second question."""
    source = ChosenBits()
    random = np.random.Generator(source)  # type: ignore[arg-type]

    def ask(layer: int, step: int) -> tuple[float, bool]:
        source.bits, source.asked = step << 9 | layer, 0
        return float(random.standard_normal()), source.asked == 1

    widths = [ask(layer, 1)[0] for layer in range(LAYERS)]
    steps = []
    for layer in range(LAYERS):
        low, high = 0, MOST
        while low < high:
            middle = (low + high) // 2
            low, high = (middle + 1, high) if ask(layer, middle)[1] else (low, middle)
        steps.append(low)
    return widths, steps


def code() -> str:
    """The whole file."""
    widths, steps = tables()
    lines = [", ".join(map(repr, widths[i : i + 4])) for i in range(0, LAYERS, 4)]
    others = [", ".join(map(str, steps[i : i + 5])) for i in range(0, LAYERS, 5)]
    body = "".join(f"  {line},\n" for line in lines)
    return HEAD + body + MIDDLE + "".join(f"  {line},\n" for line in others) + "];\n"


if __name__ == "__main__":
    FILE.write_text(code(), encoding="utf-8", newline="\n")
