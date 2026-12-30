import statistics
from pathlib import Path

import numpy as np
import pytest

from fluke.data.synthetic import Weather, World, market
from fluke.engine import Strategy, StrategyError
from fluke.honesty.leakage import Outcome, look_for_leaks
from fluke.strategies import BandReversal, Breakouts, CoinFlips, Crossings, Momentum, SingleRule
from fluke.strategies.user import load_strategy

BARS = market(World(weather=Weather.CLUSTERS, bars=400, seed=2)).bars
CLOSE = BARS.close.tolist()
FAMILIES: list[Strategy] = [
    Crossings(((1, 2), (5, 20), (10, 100))),
    Momentum((1, 7, 60)),
    BandReversal(((5, 1.0), (20, 1.5), (50, 2.0))),
    Breakouts((1, 10, 55)),
    CoinFlips(3, 5, 1),
]


def test_crossings_follow_the_definition() -> None:
    rows = Crossings(((1, 2), (5, 20))).signals(BARS, 0, 2)
    for row, (short, long) in zip(rows, ((1, 2), (5, 20)), strict=True):
        for t in range(400):
            quick, slow = CLOSE[max(0, t + 1 - short) : t + 1], CLOSE[max(0, t + 1 - long) : t + 1]
            side = 1 if statistics.fmean(quick) > statistics.fmean(slow) else -1
            assert row[t] == (side if t >= long - 1 else 0)


def test_momentum_follows_the_definition() -> None:
    row = Momentum((7,)).signals(BARS, 0, 1)[0]
    assert row[:7].tolist() == [0] * 7
    assert all(row[t] == (1 if CLOSE[t] > CLOSE[t - 7] else -1) for t in range(7, 400))


def test_band_reversal_follows_the_definition() -> None:
    row = BandReversal(((20, 1.5),)).signals(BARS, 0, 1)[0]
    side = 0
    for t in range(400):
        if t >= 19:
            part = CLOSE[t - 19 : t + 1]
            mean, reach = statistics.fmean(part), 1.5 * statistics.stdev(part)
            if CLOSE[t] < mean - reach:
                side = 1
            elif CLOSE[t] > mean + reach:
                side = -1
            elif (side == 1 and CLOSE[t] >= mean) or (side == -1 and CLOSE[t] <= mean):
                side = 0
        assert row[t] == side, t
    assert set(row) == {-1, 0, 1}


def test_breakouts_follow_the_definition() -> None:
    row = Breakouts((10,)).signals(BARS, 0, 1)[0]
    side = 0
    for t in range(400):
        if t >= 10 and CLOSE[t] > max(CLOSE[t - 10 : t]):
            side = 1
        elif t >= 10 and CLOSE[t] < min(CLOSE[t - 10 : t]):
            side = -1
        assert row[t] == side, t


def test_coins_are_fair_held_and_their_own() -> None:
    coins = CoinFlips(200, 5, 1).signals(BARS, 0, 200)
    throws = coins[:, ::5]
    np.testing.assert_array_equal(np.repeat(throws, 5, axis=1), coins)
    assert abs(throws.mean()) < 5 / np.sqrt(throws.size)
    assert len(np.unique(coins, axis=0)) == 200


@pytest.mark.parametrize("family", FAMILIES, ids=lambda family: family.name)
def test_built_in_rules_do_not_look_ahead(family: Strategy) -> None:
    assert look_for_leaks(family, BARS, cuts=20).outcome is Outcome.NOTHING_FOUND
    # A variant is the same whichever others are computed with it.
    np.testing.assert_array_equal(family.signals(BARS, 1, 3), family.signals(BARS, 0, 3)[1:])
    # More warm-up than bars gives no signal and no error.
    assert family.signals(BARS[:2], 0, 3).shape == (3, 2)


def test_refuses_settings_without_meaning() -> None:
    for make in (
        lambda: Crossings(((20, 5),)),
        lambda: Crossings(()),
        lambda: Momentum((0,)),
        lambda: BandReversal(((1, 1.0),)),
        lambda: BandReversal(((5, float("nan")),)),
        lambda: Breakouts(()),
        lambda: CoinFlips(0, 1, 1),
    ):
        with pytest.raises(ValueError, match="need"):
            make()


def test_loads_a_function_with_the_files_next_to_it(tmp_path: Path) -> None:
    (tmp_path / "fluke_test_helper.py").write_text("SIDE = -1.0\n")
    file = tmp_path / "mine.py"
    file.write_text(
        "import numpy as np\nfrom fluke_test_helper import SIDE\nprint('hello')\n"
        "def signal(bars):\n    return np.full(len(bars), SIDE)\n"
    )
    strategy = load_strategy(file)
    assert isinstance(strategy, SingleRule)
    assert strategy.name == "mine"
    assert (strategy.signals(BARS, 0, 1) == -1).all()


def test_loads_a_family(tmp_path: Path) -> None:
    file = tmp_path / "family.py"
    file.write_text(
        "from fluke.strategies import Momentum\nstrategy = Momentum((1, 2))\n", encoding="utf-8"
    )
    assert load_strategy(file) == Momentum((1, 2))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("x = 1", "must define either"),
        ("strategy = 1\ndef signal(bars): ...", "must define either"),
        ("signal = 3", "is not a function"),
        ("strategy = 3", "no name and no variants and no signals"),
        ("1 / 0", "ZeroDivisionError"),
        ("raise SystemExit(0)", "SystemExit"),
        ("def", "SyntaxError"),
    ],
)
def test_says_what_is_wrong_with_a_file(tmp_path: Path, text: str, message: str) -> None:
    file = tmp_path / "bad.py"
    file.write_text(text)
    with pytest.raises(StrategyError, match=message):
        load_strategy(file)
