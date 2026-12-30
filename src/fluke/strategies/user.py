"""Loads a strategy from a Python file of the user."""

import contextlib
import importlib.util
import io
import sys
from pathlib import Path
from typing import Final, cast

from fluke.engine.run import Strategy, StrategyError
from fluke.strategies.rules import SingleRule

MODULE: Final = "_fluke_user_strategy"


def load_strategy(file: Path) -> Strategy:
    """Run the file, with all rights of the user, and take what it defines.

    This is no sandbox. What the file prints is dropped.
    """
    spec = importlib.util.spec_from_file_location(MODULE, file.resolve())
    if spec is None or spec.loader is None:
        raise StrategyError(f"{file} is not a Python file")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE] = module  # Some decorators look the module up by its name.
    sys.path.insert(0, str(file.resolve().parent))  # Files next to it can be imported.
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(module)
    except (Exception, SystemExit) as error:
        raise StrategyError(f"{file} failed: {type(error).__name__}: {error}") from error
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
    return cast("Strategy", strategy)
