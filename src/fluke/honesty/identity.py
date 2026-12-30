"""A checksum of a strategy and its settings, so that a check belongs to exactly one of them."""

import hashlib
import types
from dataclasses import fields, is_dataclass

import numpy as np


def strategy_key(strategy: object) -> str:
    """The same for the same code with the same settings, also in another program.

    Lists, dictionaries and sets are left out, because strategies use them as a memory that changes
    from call to call. The checksums of the signals, which are compared as well, cover what they do.
    """
    return hashlib.sha256(_described(strategy, ()).encode()).hexdigest()


def _described(value: object, above: tuple[int, ...]) -> str:
    """`above` has the objects that this one is a part of, as two may be parts of each other."""
    if value is None or isinstance(value, bool | int | float | complex | str | bytes | np.generic):
        return f"{type(value).__name__} {value!r}"
    if (
        id(value) in above
        or len(above) > 20
        or isinstance(value, list | dict | set | types.ModuleType)
    ):
        return type(value).__name__
    inner = (*above, id(value))
    if isinstance(value, tuple | frozenset):
        parts = [_described(part, inner) for part in value]
        return f"{type(value).__name__}({','.join(parts)})"
    if isinstance(value, np.ndarray):
        digest = hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()
        return f"array {value.dtype} {value.shape} {digest}"
    if isinstance(value, types.CodeType):
        names = (value.co_names, value.co_varnames, value.co_consts)
        return f"code {value.co_code.hex()} {_described(names, inner)}"
    if isinstance(value, types.FunctionType):
        cells = tuple(_content(cell) for cell in value.__closure__ or ())
        rest = (value.__defaults__, cells)
        return f"{_place(value)} {_described(value.__code__, inner)} {_described(rest, inner)}"
    if isinstance(value, types.MethodType):
        return f"{_described(value.__func__, inner)} of {_described(value.__self__, inner)}"
    if isinstance(value, type):
        return _place(value)
    kind = type(value)
    if is_dataclass(value):
        settings = {field.name: getattr(value, field.name, None) for field in fields(value)}
    else:
        settings = dict(getattr(value, "__dict__", {}))
    parts = [f"{name}={_described(part, inner)}" for name, part in sorted(settings.items())]
    code = [_described(getattr(kind, name, None), inner) for name in ("signals", "__call__")]
    return f"{_place(kind)}({','.join(parts)}) {' '.join(code)}"


def _content(cell: types.CellType) -> object:
    try:
        return cell.cell_contents
    except ValueError:  # The name has no value yet.
        return None


def _place(value: type | types.FunctionType) -> str:
    return f"{value.__module__}.{value.__qualname__}"
