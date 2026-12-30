import importlib
import inspect
import pkgutil
import re
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest

import fluke
from fluke.compiled import Floats
from fluke.data.bars import Bars, Market
from fluke.data.synthetic import Weather, World, market
from fluke.engine import CostModel, Metrics, StrategyError, backtest
from fluke.engine.run import UnauditedSignals
from fluke.honesty import ledger as ledgers
from fluke.honesty.dependence import group_sums
from fluke.honesty.ledger import Ledger, LedgerError
from fluke.strategies import CoinFlips, Momentum
from tests.worlds import COSTS, FREE, from_closes

PRICES = from_closes(*(100 + t * 7 % 11 for t in range(50)))


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "study.ledger"


def change(file: Path, command: str) -> None:
    with closing(sqlite3.connect(file, autocommit=True)) as connection:
        connection.execute(command)


def test_a_variant_is_on_the_disk_before_its_result(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = Ledger.new(file)
    measure = fluke.engine.run._measured
    counted = []

    def measured(*arguments: Floats, keep: bool = False) -> tuple[Metrics, Floats, Floats]:
        # Another reader sees the entry, so it is not only in the memory of this one.
        counted.append((len(arguments[0]), Ledger(file).trials()))
        return measure(*arguments, keep=keep)  # type: ignore[arg-type]

    monkeypatch.setattr("fluke.engine.run._measured", measured)
    monkeypatch.setattr("fluke.engine.run.BLOCK_BYTES", 8 * 50 * 4)
    backtest(PRICES, CoinFlips(10, 1, 0), COSTS, ledger)
    # Buy-and-hold first, which is no trial, and then blocks of variants.
    assert counted == [(1, 0), (4, 4), (4, 8), (2, 10)]


def test_a_crash_before_the_result_keeps_the_trial(file: Path) -> None:
    Ledger.new(file)
    program = """
import os, sys
from pathlib import Path
import fluke.engine.run as run
from fluke.honesty.ledger import Ledger
from fluke.strategies import CoinFlips
from tests.worlds import COSTS, from_closes
measure = run._measured
run._measured = lambda signals, *rest, **more: (
    os._exit(9) if len(signals) == 3 else measure(signals, *rest, **more)
)
run.backtest(from_closes(1, 2, 3, 2), CoinFlips(3, 1, 0), COSTS, Ledger(Path(sys.argv[1])))
"""
    crashed = subprocess.run([sys.executable, "-c", program, str(file)], check=False)  # noqa: S603
    assert crashed.returncode == 9
    assert Ledger(file).trials() == 3


def test_no_public_way_to_a_result_goes_around_the_ledger(file: Path) -> None:
    class Forgetful(Ledger):
        """A ledger that could leave out what it likes."""

    for wrong in (None, "ledger", Forgetful.new(file)):
        with pytest.raises(TypeError, match="without a ledger"):
            backtest(PRICES, Momentum((1,)), COSTS, wrong)  # type: ignore[arg-type]
    ledger = Ledger.new(file.with_name("other"))
    for name in ("record", "trials", "counts"):
        with pytest.raises(AttributeError):
            setattr(ledger, name, lambda **_: None)
    # Everything public in the package that gives results must ask for a ledger.
    givers = set()
    for module in pkgutil.walk_packages(fluke.__path__, "fluke."):
        for name, value in vars(importlib.import_module(module.name)).items():
            if name.startswith("_"):
                continue
            if inspect.isclass(value) and value.__module__.startswith("fluke"):
                for method in vars(value).values():
                    if inspect.isfunction(method):
                        given = str(inspect.signature(method).return_annotation)
                        assert not re.search(r"\b(Metrics|Results)\b", given), (value, method)
            if not inspect.isfunction(value):
                continue
            signature = inspect.signature(value)
            if re.search(r"\b(Metrics|Results|FinalResults)\b", str(signature.return_annotation)):
                givers.add(value.__name__)
                assert signature.parameters["ledger"].default is inspect.Parameter.empty
    assert givers == {"backtest", "open_final_period"}


def test_without_a_working_ledger_there_is_no_result(file: Path) -> None:
    ledger = Ledger.new(file)
    file.unlink()
    with pytest.raises(LedgerError, match="There is no ledger"):
        backtest(PRICES, Momentum((1,)), COSTS, ledger)
    assert not file.exists()


def test_what_counts_as_the_same_variant(file: Path) -> None:
    ledger = Ledger.new(file)
    first = backtest(PRICES, Momentum((1, 2, 3)), COSTS, ledger)
    assert (first.trials, first.trials_in_market, first.entry.number) == (3, 3, 2)
    # Again, with other costs, under another name, and with another last signal: nothing new.
    rows = Momentum((1,)).signals(PRICES.bars, 0, 1).copy()
    rows[0, -1] *= -1
    rows[rows == 0] = -0.0
    for strategy, costs in ((Momentum((1, 2, 3)), FREE), (UnauditedSignals(rows, "x"), COSTS)):
        assert backtest(PRICES, strategy, costs, ledger).trials == 3
    assert backtest(PRICES, Momentum((3, 4)), COSTS, ledger).trials == 4
    # Another market, also one bar more of the same, counts anew.
    longer = Market("made-up", PRICES.bars[:49], 252, PRICES.origin)
    other = backtest(longer, Momentum((1,)), COSTS, ledger)
    assert (other.trials, other.trials_in_market, other.entry.number) == (5, 1, 10)
    assert ledger.trials() == Ledger(file).trials() == 5
    assert ledger.trials(PRICES.bars.fingerprint()) == 4


def test_two_spellings_of_the_same_value_are_the_same_market() -> None:
    """Zero has a sign, and there are many kinds of NaN."""
    time = PRICES.bars.time[:4]
    close = np.array([1.0, 2.0, 3.0, 2.0])
    odd = np.array([0x7FF8000000000001], dtype=np.uint64).view(np.float64)[0]
    one = Bars(time, close, close, close, close, np.array([0.0, 1, 0, np.nan]))
    other = Bars(time, close, close, close, close, np.array([-0.0, 1, -0.0, odd]))
    assert one.fingerprint() == other.fingerprint()


def test_what_is_no_signal_is_no_trial(file: Path) -> None:
    ledger = Ledger.new(file)
    with pytest.raises(StrategyError):
        backtest(PRICES, UnauditedSignals(np.full(50, 2.0)), COSTS, ledger)
    assert ledger.trials() == 0


def test_two_programs_write_at_the_same_time(file: Path) -> None:
    Ledger.new(file)
    program = """
import sys
from pathlib import Path
from fluke.honesty.ledger import Ledger
ledger = Ledger(Path(sys.argv[1]))
for i in range(40):
    ledger.record(market="m", market_key="k", strategy="s", first=0, costs="", bars_per_year=252,
                  trials=[bytes([int(sys.argv[2]), i]) + bytes(30)])
    ledger.trials()
"""
    running = [
        subprocess.Popen([sys.executable, "-c", program, str(file), str(number)])  # noqa: S603
        for number in range(3)
    ]
    assert [process.wait(120) for process in running] == [0, 0, 0]
    assert Ledger(file).trials() == 120


def test_threads_can_share_one_ledger(file: Path) -> None:
    ledger = Ledger.new(file)
    threads = [
        threading.Thread(target=backtest, args=(PRICES, Momentum((i + 1,)), COSTS, ledger))
        for i in range(8)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert ledger.trials() == Ledger(file).trials() == 8


def test_waits_only_so_long_for_another_program(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger = Ledger.new(file)
    monkeypatch.setattr(ledgers, "WAIT_SECONDS", 0.05)
    with closing(sqlite3.connect(file, autocommit=True)) as other:
        other.execute("BEGIN EXCLUSIVE")
        with pytest.raises(LedgerError, match="Nothing was written"):
            backtest(PRICES, Momentum((1,)), COSTS, ledger)
    assert ledger.trials() == 0


@pytest.mark.parametrize(
    ("command", "message"),
    [
        ("DELETE FROM entries WHERE number = 6", "the last entries are missing"),
        ("DELETE FROM entries WHERE number = 2", "entry 2 is missing"),
        ("DELETE FROM entries", "the last entries are missing"),
        ("UPDATE entries SET facts = replace(facts, 'momentum', 'other')", "entry 1 was changed"),
        ("UPDATE entries SET trials = zeroblob(32) WHERE number = 2", "entry 2 was changed"),
        ("UPDATE entries SET trials = zeroblob(0) WHERE number = 3", "entry 3 was changed"),
        ("UPDATE entries SET data = zeroblob(260) WHERE number = 4", "entry 4 was changed"),
        ("PRAGMA user_version = 9", "not a ledger of this version"),
        ("DROP TABLE entries", "cannot be used"),
    ],
)
def test_notices_a_changed_ledger(file: Path, command: str, message: str) -> None:
    ledger = Ledger.new(file)
    for back in (1, 2, 3):
        backtest(PRICES, Momentum((back,)), COSTS, ledger)
    change(file, command)
    with pytest.raises(LedgerError, match=message):
        Ledger(file)


def test_notices_an_older_copy_while_it_is_open(file: Path) -> None:
    ledger = Ledger.new(file)
    backtest(PRICES, Momentum((1,)), COSTS, ledger)
    old = file.read_bytes()
    backtest(PRICES, Momentum((2,)), COSTS, ledger)
    file.write_bytes(old)
    with pytest.raises(LedgerError, match="there before are gone"):
        backtest(PRICES, Momentum((3,)), COSTS, ledger)
    # A new program cannot know that there was more. The document says so.
    assert Ledger(file).trials() == 1


def test_notices_a_broken_file(file: Path) -> None:
    ledger = Ledger.new(file)
    backtest(PRICES, CoinFlips(500, 1, 0), COSTS, ledger)
    content = file.read_bytes()
    for broken in (content[: len(content) // 2], b"x" * 5000, content[:100] + bytes(5000), b""):
        file.write_bytes(broken)
        with pytest.raises(LedgerError):
            Ledger(file)


def test_notices_changes_of_old_entries_while_it_is_open(file: Path) -> None:
    ledger = Ledger.new(file)
    for back in (1, 2):
        backtest(PRICES, Momentum((back,)), COSTS, ledger)
    change(file, "UPDATE entries SET trials = zeroblob(32) WHERE number = 1")
    with pytest.raises(LedgerError, match="entry 1 was changed"):
        ledger.trials()
    with pytest.raises(LedgerError, match="entry 1 was changed"):
        backtest(PRICES, Momentum((3,)), COSTS, ledger)


def test_stays_with_its_file_when_the_folder_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    here, there = tmp_path / "here", tmp_path / "there"
    for folder in (here, there):
        folder.mkdir()
        Ledger.new(folder / "study")
    monkeypatch.chdir(here)
    ledger = Ledger(Path("study"))
    monkeypatch.chdir(there)
    backtest(PRICES, Momentum((1,)), COSTS, ledger)
    assert Ledger(here / "study").trials() == 1
    assert Ledger(there / "study").trials() == 0


def test_starts_again_after_a_crash_at_the_start(file: Path) -> None:
    file.touch()
    with pytest.raises(LedgerError, match="is empty"):
        Ledger(file)
    assert Ledger.new(file).trials() == 0
    with pytest.raises(LedgerError, match="exists already"):
        Ledger.new(file)


def test_both_counts_belong_to_the_same_moment(file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ledger, other = Ledger.new(file), Ledger(file)
    read = Ledger._refresh
    late = iter(range(5, 100))

    def refresh(self: Ledger) -> None:
        read(self)
        if self is ledger:  # Another program is quick each time.
            backtest(PRICES, Momentum((next(late),)), COSTS, other)

    monkeypatch.setattr(Ledger, "_refresh", refresh)
    result = backtest(PRICES, Momentum((1,)), COSTS, ledger)
    assert result.trials == result.trials_in_market


def test_a_strategy_cannot_change_its_signals_after_the_entry(
    file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = np.zeros((1, 50))
    record = Ledger.record

    def slow(self: Ledger, **facts: object) -> object:
        entry = record(self, **facts)  # type: ignore[arg-type]
        shared[:] = 1.0
        return entry

    monkeypatch.setattr(Ledger, "record", slow)
    result = backtest(PRICES, UnauditedSignals(shared), COSTS, Ledger.new(file))
    assert result.metrics.exposure[0] == 0


def test_never_replaces_or_silently_makes_a_file(file: Path) -> None:
    with pytest.raises(LedgerError, match="There is no ledger"):
        Ledger(file)
    assert not file.exists()
    file.write_text("mine")
    with pytest.raises(LedgerError, match="exists already"):
        Ledger.new(file)
    assert file.read_text() == "mine"


def test_costs_of_a_result_are_in_its_entry(file: Path) -> None:
    result = backtest(
        PRICES, Momentum((1,)), CostModel(fee=0.5, spread=0, slippage=0), Ledger.new(file)
    )
    with closing(sqlite3.connect(file)) as connection:
        facts, _ = connection.execute("SELECT facts, digest FROM entries").fetchone()
        digest = connection.execute("SELECT digest FROM entries WHERE number = 2").fetchone()[0]
    assert "0.5" in facts
    assert '"bars_per_year": 252.0' in facts
    assert digest.hex() == result.entry.digest


def test_keeps_what_every_variant_reached(file: Path) -> None:
    prices = market(World(weather=Weather.CLUSTERS, bars=1001, seed=0))
    ledger, rule = Ledger.new(file), Momentum((2, 5, 9))
    costs = COSTS.model_dump_json()
    backtest(prices, rule, FREE, ledger)
    for model in (COSTS, CostModel(fee=0.01, spread=0, slippage=0), COSTS):
        results = backtest(prices, rule, model, ledger, keep_returns=True)
    assert results.returns is not None
    (found,) = Ledger(file).measured(costs).values()
    assert (found.keys, found.missing) == (results.trial_keys, 0)
    np.testing.assert_allclose(found.sums, group_sums(results.returns), atol=1e-7)
    np.testing.assert_allclose(found.deviations, results.returns.std(axis=1, ddof=1), rtol=1e-6)
    # With other costs there is nothing, so the last ones that were not free are taken.
    (other,) = ledger.measured("").values()
    assert (other.sums.sum(axis=1) < found.sums.sum(axis=1)).all()
    with closing(sqlite3.connect(file)) as connection:
        sizes = [row[0] for row in connection.execute("SELECT length(data) FROM entries")]
    marks = 8 * len(prices.bars.marks())
    # The bars once, and each result once, with 65 numbers of 4 bytes.
    assert sizes == [marks, 780, 0, 780, 0, 780, 0, 0]


def test_only_written_variants_can_have_results(file: Path) -> None:
    ledger = Ledger.new(file)
    with pytest.raises(ValueError, match="Only variants"):
        ledger.measure(
            market="m", market_key="k", costs="{}", trials=[bytes(32)], rows=np.zeros((1, 65))
        )


def test_the_same_bars_are_noticed_by_their_content(file: Path) -> None:
    whole = market(World(weather=Weather.CLUSTERS, bars=1001, seed=0)).bars
    other = market(World(weather=Weather.CLUSTERS, bars=1001, seed=1)).bars
    ledger = Ledger.new(file)
    adjusted = Bars.from_closes(whole.time[:600], whole.close[:600] / 7)
    ledger.record(
        market="m", market_key="k", strategy="s", first=0, costs="{}", bars_per_year=252,
        trials=[bytes(32)], marks=adjusted.marks(),
    )  # fmt: skip

    def known(bars: Bars) -> float:
        return ledger.open_final(
            market="x", market_key="y", strategy="s", variant=0, marks=bars.marks()
        ).known

    assert known(whole[599:700]) == 0
    assert known(whole[549:650]) == 0.5
    assert known(other[100:300]) == 0
    assert known(whole[640:740]) == pytest.approx(59 / 99), "an earlier final period counts, too"


def test_a_long_market_keeps_a_part_of_its_marks(file: Path) -> None:
    marks = np.random.default_rng(0).integers(0, 2**64, 300_000, dtype=np.uint64)
    every, kept = ledgers._thinned(marks)
    assert every == 8
    assert len(kept) <= ledgers.MOST_MARKS
    ledger = Ledger.new(file)
    for name, part in (("a", marks), ("b", marks[:10])):
        ledger.record(
            market=name, market_key=name, strategy="s", first=0, costs="{}", bars_per_year=252,
            trials=[bytes(32)], marks=part,
        )  # fmt: skip
    seen = ledger.open_final(
        market="x", market_key="y", strategy="s", variant=0, marks=marks[-1000:]
    )
    assert seen.known == 1
    assert not seen.is_new
    with pytest.raises(ValueError, match="says nothing"):
        ledger.close_final(seen, market_key="a", trial=bytes(32), value=0.01)


def test_knows_its_own_entries(tmp_path: Path) -> None:
    one, two = (Ledger.new(tmp_path / name) for name in ("one", "two"))
    first = backtest(PRICES, Momentum((1,)), COSTS, one).entry
    backtest(PRICES, Momentum((2,)), COSTS, two)
    assert one.holds(first)
    assert Ledger(one.path).holds(first)
    assert not two.holds(first)
    assert not one.holds(ledgers.Entry(0, first.digest))
    assert not one.holds(ledgers.Entry(99, first.digest))
