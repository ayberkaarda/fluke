import re
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from fluke import __version__
from fluke.bench import EngineSpeed
from fluke.cli import app
from fluke.honesty.verdict import Judgement


def test_version() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output == f"fluke {__version__}\n"


@pytest.mark.parametrize("arguments", [["--help"], []])
def test_help_says_what_it_is_not(arguments: list[str]) -> None:
    result = CliRunner().invoke(app, arguments)
    assert "not investment advice" in " ".join(result.output.split())


def run(*arguments: str) -> Result:
    return CliRunner().invoke(app, list(arguments))


def test_makes_keeps_and_shows_a_synthetic_market(tmp_path: Path) -> None:
    made = run(
        "data",
        "synthetic",
        "--weather",
        "clusters",
        "--signal",
        "momentum",
        "--folder",
        str(tmp_path),
    )
    assert made.exit_code == 0, made.output
    shown = run("data", "show", str(next(tmp_path.iterdir())))
    assert re.fullmatch(
        r"synthetic-clusters-0-[0-9a-f]{8}: 2520 bars from 2000-01-03 to 2009-08-28\n",
        shown.output,
    )


def test_other_settings_never_replace_a_world(tmp_path: Path) -> None:
    folder = ("--folder", str(tmp_path))
    for more in ((), ("--signal", "momentum"), ("--signal", "hidden"), ("--bars", "300")):
        assert run("data", "synthetic", "--weather", "clusters", *more, *folder).exit_code == 0
    assert len(list(tmp_path.iterdir())) == 4
    again = run("data", "synthetic", "--weather", "clusters", *folder)
    assert "replaced an older file" in again.output
    assert len(list(tmp_path.iterdir())) == 4


def test_checks_a_file_of_the_user_and_prints_no_price(tmp_path: Path) -> None:
    file = tmp_path / "mine.csv"
    file.write_text("date,close\n2024-01-01,777\n2024-01-02,778\n2024-01-06,779\n")
    result = run("data", "csv", str(file), "--folder", str(tmp_path / "kept"))
    assert result.exit_code == 0, result.output
    assert "missing-bars: 1" in result.output
    assert not any(price in result.output.split("kept as")[0] for price in ("777", "778", "779"))
    assert (tmp_path / "kept/mine.parquet").exists()


def test_errors_are_one_message_and_no_traceback(tmp_path: Path) -> None:
    file = tmp_path / "bad.csv"
    file.write_text("date,close\n2024-01-01,x\n")
    for arguments, message in (
        (("csv", str(file), "--folder", str(tmp_path)), "line 2: the close 'x' is not a number"),
        (("synthetic", "--weather", "clusters", "--bars", "1"), "bars: Input should be"),
        (("synthetic", "--weather", "regimes", "--signal", "hidden", "--sharpe", "99"), "sharpe:"),
        (("french", "--accept-terms", "--industries", "11"), "There are files with 5, 10"),
        (("show", str(file)), "is not a Parquet file"),
    ):
        result = run("data", *arguments)
        assert result.exit_code == 1, result.output
        assert message in result.output
        assert "Traceback" not in result.output


def test_downloads_nothing_before_the_terms_are_accepted() -> None:
    result = run("data", "french")
    assert result.exit_code == 2
    assert "data_library.html" in result.output


CAUSAL = "import numpy as np\ndef signal(bars):\n    return np.sign(bars.close - bars.open)\n"
AHEAD = CAUSAL.replace("bars.close - bars.open", "np.append(bars.returns(), 0)")


@pytest.mark.parametrize(
    ("text", "code", "message"),
    [
        (CAUSAL, 0, "nothing-found"),
        (AHEAD, 3, "first: the signal of variant 0 at bar"),
        (
            "import numpy as np\ndef signal(bars):\n    return np.random.random(len(bars))",
            3,
            "unrep",
        ),
        (
            "import numpy as np\ndef signal(bars):\n    return np.ones(len(bars))",
            0,
            "never changes",
        ),
        ("def signal(bars):\n    return [2] * len(bars)", 1, "has the signal 2.0 at bar 0"),
        ("def signal(bars):\n    raise KeyError('x')", 1, "failed with all 1500 bars: KeyError"),
        ("def signal(bars):\n    raise SystemExit(0)", 1, "SystemExit"),
        ("def signal(bars):\n    return [0 / (len(bars) == 1500)] * len(bars)", 1, "uncheckable"),
        (AHEAD, 3, "rounding alone can do this"),
        (AHEAD, 3, "changes of the signal"),
        (  # The high of a day, known at its first hour. Daily bars cannot show this.
            """import numpy as np
def signal(bars):
    _, day = np.unique(bars.time.astype("datetime64[D]"), return_inverse=True)
    high = np.zeros(day.max() + 1)
    np.maximum.at(high, day, bars.high)
    return np.where(bars.close < 0.99 * high[day], 1.0, 0.0) * (np.bincount(day).max() > 1)""",
            3,
            "synthetic-hourly-2: leak",
        ),
        (  # Holes in the volume, filled with the mean of everything.
            """import numpy as np
def signal(bars):
    volume = np.where(np.isnan(bars.volume), np.nanmean(bars.volume), bars.volume)
    return np.where(np.isnan(bars.volume) & (volume > 0), 1e-5 * volume, 0.0)""",
            3,
            "synthetic-hourly-2: leak",
        ),
        (  # A memory of the module.
            """import numpy as np
table = {}
def signal(bars):
    if not table:
        table.update(zip(bars.time.tolist(), np.tanh(bars.close - bars.close.mean())))
    return np.array([table.get(t, 0.0) for t in bars.time.tolist()])""",
            3,
            "leak",
        ),
        (
            """import numpy as np
def signal(bars):
    assert not np.isnan(bars.volume).any()
    return np.sign(bars.close - bars.open)""",
            0,
            "does not work with holes in the volume",
        ),
        ("", 1, "must define either"),
    ],
)
def test_check_a_file_of_the_user(tmp_path: Path, text: str, code: int, message: str) -> None:
    file = tmp_path / "my_strategy.py"
    file.write_text(text)
    result = run("check", str(file), "--cuts", "10")
    assert result.exit_code == code, result.output
    assert message in result.output
    assert "Traceback" not in result.output


def test_check_with_prices_that_were_kept(tmp_path: Path) -> None:
    run("data", "synthetic", "--weather", "regimes", "--bars", "300", "--folder", str(tmp_path))
    file = tmp_path / "my_strategy.py"
    file.write_text(AHEAD)
    kept = next(tmp_path.glob("*.parquet"))
    result = run("check", str(file), "--market", str(kept), "--cuts", "5")
    assert result.exit_code == 3
    assert result.output.count("synthetic-") == 1


def test_run_gives_a_verdict_and_counts_on(tmp_path: Path) -> None:
    kept = tmp_path / "prices"
    run("data", "synthetic", "--weather", "regimes", "--bars", "800", "--folder", str(kept))
    file = tmp_path / "my_strategy.py"
    file.write_text(CAUSAL)
    given = ("--market", str(next(kept.iterdir())), "--ledger", str(tmp_path / "study.ledger"))
    costs = ("--fee", "0.001", "--spread", "0.0005", "--slippage", "0.1")
    first = run("run", str(file), *given, *costs)
    assert first.exit_code == 0, first.output
    assert "Verdict: consistent with luck" in first.output
    assert "1 trials in the study" in first.output
    file.write_text(CAUSAL.replace("bars.close - bars.open", "bars.open - bars.close"))
    again = run("run", str(file), *given, *costs, "--json")
    assert Judgement.model_validate_json(again.output).trials == 2
    file.write_text(AHEAD)
    leak = run("run", str(file), *given, *costs)
    assert "No verdict: uses bars that were not known yet" in leak.output
    free = run("run", str(file), *given, "--fee", "0", "--spread", "0", "--slippage", "0")
    assert "No verdict: without costs" in free.output
    wrong = run("run", str(file), *given, "--fee", "9", "--spread", "0", "--slippage", "0")
    assert wrong.exit_code == 1
    assert "fee: Input should be" in wrong.output


def test_check_says_that_it_runs_the_file_without_a_sandbox() -> None:
    text = " ".join(run("check", "--help").output.split())
    assert "no sandbox" in text
    assert "is no proof" in text
    assert "2 if an option is wrong" in text
    assert run("check", __file__, "--cuts", "0").exit_code == 2


def test_bench_takes_more_variants_than_one_block_of_random_positions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("fluke.engine.run.BLOCK_BYTES", 8 * 1000 * 300)
    result = run("bench", "--variants", "1000", "--bars", "1000", "--repeats", "1")
    assert result.exit_code == 0, result.output


def test_bench_prints_its_times_and_where_they_come_from() -> None:
    result = run("bench", "--variants", "20", "--bars", "500", "--threads", "2", "--repeats", "2")
    assert result.exit_code == 0, result.output
    speed = EngineSpeed.model_validate_json(result.output)
    assert (speed.variants, speed.bars, speed.threads) == (20, 500, 2)
    assert len(speed.engine_seconds) == len(speed.rule_seconds) == 2
    assert speed.origin.packages["numba"] == "0.68.1"


@pytest.mark.parametrize(
    "command",
    [
        "",
        "data",
        "data french",
        "data csv",
        "data synthetic",
        "data show",
        "bench",
        "check",
        "run",
        "report",
    ],
)
def test_no_help_recommends_anything(command: str) -> None:
    result = run(*command.split(), "--help")
    assert result.exit_code == 0
    assert not re.search(r"\b(buy|sell now|profitable|safe)\b", result.output, re.IGNORECASE)


def test_forecasts_are_compared_with_baselines(tmp_path: Path) -> None:
    made = run(
        *("data", "synthetic", "--weather", "regimes", "--bars", "1700"),
        *("--folder", str(tmp_path)),
    )
    assert made.exit_code == 0, made.output
    file, ledger = str(next(tmp_path.iterdir())), str(tmp_path / "study.ledger")
    given = ("--market", file, "--ledger", ledger)
    sizes = run("forecast", "volatility", *given)
    assert sizes.exit_code == 0, sizes.output
    assert "195 judged bars, 5 trials" in sizes.output
    assert re.search(r"adapted HAR regression: [+-]\d\.\d{4}, \d+\.\d%", sizes.output)
    assert re.search(r"90%: up to \d+\.\d\d% to each side", sizes.output)
    costs = ("--fee", "0.001", "--spread", "0", "--slippage", "0")
    ways = run("forecast", "direction", *given, *costs)
    assert ways.exit_code == 0, ways.output
    # Two ways that say the same at every bar are one trial, so there can be less than 12.
    assert re.search(r"199 judged bars, (9|10|11|12) trials", ways.output)
    assert re.search(r"always up: \d+\.\d% right, 100\.0% answered, up\n", ways.output)
    assert re.search(r"boosted trees with abstention: .*, (up|down|no opinion)\n", ways.output)
    assert re.search(r"if the price moves: \d+% to \d+%", ways.output)


def test_too_few_bars_for_a_forecast_are_an_error(tmp_path: Path) -> None:
    run("data", "synthetic", "--weather", "regimes", "--bars", "900", "--folder", str(tmp_path))
    file = str(next(tmp_path.iterdir()))
    found = run("forecast", "volatility", "--market", file, "--ledger", str(tmp_path / "a.ledger"))
    assert found.exit_code == 1
    assert "The plan needs more than 1505 bars" in found.output
