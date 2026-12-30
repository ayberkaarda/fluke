"""The race: many rules that toss a coin, the winner, and what is left of it in new bars."""

import dataclasses
import tempfile
from pathlib import Path
from typing import Final

import numpy as np
from pydantic import BaseModel, ConfigDict

from fluke.data.bars import Market
from fluke.engine import CostModel, backtest
from fluke.honesty.ledger import Ledger
from fluke.honesty.sharpe import sharpe_ratios
from fluke.honesty.verdict import Judgement, NoVerdict, audit
from fluke.strategies import CoinFlips

HOLD: Final = 5
"""Bars until the next throw."""


class Standing(BaseModel):
    """Where the winner is among all rules in one period. The ratios are annual, after costs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    bars: int
    winner: float
    place: int
    """1 is the best."""
    best: float
    middle: float
    """Half of the rules are better."""


class Race(BaseModel):
    """What happened. No rule knows anything, so all differences are luck."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    market: str
    rules: int
    seed: int
    winner: int
    """Its number, counted from 0."""
    old: Standing
    new: Standing
    verdict: Judgement


def race(market: Market, rules: int, new_bars: int, costs: CostModel, seed: int) -> Race:
    """Let the rules run, pick the best one, and then show it the last bars of the market.

    It has a ledger of its own that is thrown away, because it is no part of anybody's study: a
    coin says nothing about a rule.
    """
    if rules < 2:
        raise ValueError("A race needs at least 2 rules")
    known = len(market.bars) - new_bars
    if known < 2:
        raise ValueError(f"{new_bars} new bars leave nothing of {len(market.bars)} for the search")
    coins = CoinFlips(rules, HOLD, seed)
    before = dataclasses.replace(market, bars=market.bars[:known], truth=None)
    whole = dataclasses.replace(market, truth=None)
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "race.ledger")
        # The verdict comes first. After it, nobody chooses anything any more.
        verdict = audit(before, coins, costs, ledger, final=whole, seed=seed)
        if isinstance(verdict, NoVerdict):
            raise ValueError(f"No race here: {verdict.reason}, {verdict.detail}")
        results = backtest(whole, coins, costs, ledger, keep_returns=True)
    assert results.returns is not None  # noqa: S101
    ratios = [
        sharpe_ratios(part) * np.sqrt(market.bars_per_year)
        for part in (results.returns[:, : known - 1], results.returns[:, known - 1 :])
    ]
    old, new = (
        Standing(
            bars=bars,
            winner=float(of[verdict.variant]),
            place=1 + int(np.count_nonzero(of > of[verdict.variant])),
            best=float(np.nanmax(of)),
            middle=float(np.nanmedian(of)),
        )
        for of, bars in zip(ratios, (known, new_bars), strict=True)
    )
    return Race(
        market=market.name,
        rules=rules,
        seed=seed,
        winner=verdict.variant,
        old=old,
        new=new,
        verdict=verdict,
    )
