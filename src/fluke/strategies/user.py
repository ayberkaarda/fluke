"""Loads a strategy from a Python file of the user."""

import contextlib
import importlib.machinery
import importlib.util
import io
import sys
from pathlib import Path
from types import CodeType
from typing import Final, cast

from fluke.engine.run import Strategy, StrategyError, variants_of
from fluke.strategies.rules import SingleRule

MODULE: Final = "_fluke_user_strategy"


class _Source(importlib.machinery.SourceFileLoader):
    """Compiles the file each time.

    Python would take the compiled code of an earlier run if the file has the same length and was
    changed in the same second. A trial would then be counted and judged with the old code.
    """

    def get_code(self, fullname: str) -> CodeType:
        path = self.get_filename(fullname)
        code: CodeType = self.source_to_code(self.get_data(path), path)
        return code


def load_strategy(file: Path) -> Strategy:
    """Run the file, with all rights of the user, and take what it defines.

    This is no sandbox. What the file prints is dropped. Files next to it can be imported at its
    top, but not later from inside of a function. Each call starts with nothing in memory.
    """
    place = file.resolve()
    loader = _Source(MODULE, str(place)) if place.suffix == ".py" else None
    spec = importlib.util.spec_from_file_location(MODULE, place, loader=loader)
    if spec is None or spec.loader is None:
        raise StrategyError(f"{file} is not a Python file")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module  # Some decorators look the module up by its name.
    folder = file.resolve().parent
    sys.path.insert(0, str(folder))  # Files next to it can be imported.
    before = set(sys.modules)
    # The same holds for the files next to it, so nothing compiled is left there.
    keeps, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(module)
    except (Exception, SystemExit) as error:
        raise StrategyError(f"{file} failed: {type(error).__name__}: {error}") from error
    finally:
        sys.dont_write_bytecode = keeps
        with contextlib.suppress(ValueError):  # The file may have changed the path itself.
            sys.path.remove(str(folder))
        # Another strategy may have another file with the same name next to it.
        for name in set(sys.modules) - before:
            if _is_next_to_it(folder, name.partition(".")[0]):
                del sys.modules[name]
    strategy, rule = getattr(module, "strategy", None), getattr(module, "signal", None)
    if (strategy is None) == (rule is None):
        raise StrategyError(f"{file} must define either `signal(bars)` or `strategy`")
    if rule is not None:
        if not callable(rule):
            raise StrategyError(f"`signal` in {file} is not a function")
        return SingleRule(rule, file.stem)
    missing = [name for name in ("name", "variants", "signals") if not hasattr(strategy, name)]
    if missing:
        raise StrategyError(f"`strategy` in {file} has no {' and no '.join(missing)}")
    loaded = cast("Strategy", strategy)
    variants_of(loaded)
    return loaded


def _is_next_to_it(folder: Path, name: str) -> bool:
    return (folder / f"{name}.py").is_file() or (folder / name).is_dir()
