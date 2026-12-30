import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from fluke import provenance
from fluke.cli import app
from fluke.data import store
from fluke.data.synthetic import Weather, World, market
from fluke.honesty.verdict import Judgement, NoVerdict, Reason
from fluke.report import MAX_BYTES, Report, report
from tests.test_verdict import start

RULE = "import numpy as np\ndef signal(bars):\n    return np.sign(bars.close - bars.open)\n"
FAILS = RULE.replace(
    "    return",
    "    if len(bars) < 900:\n"
    "        raise RuntimeError(f'C:/Users/me: close was {bars.close[0]}')\n"
    "    return",
)


def run(*arguments: str) -> Result:
    return CliRunner().invoke(app, list(arguments))


class Desk:
    """A folder with a rule, a market and the same one with later bars."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.whole = market(World(weather=Weather.REGIMES, bars=1201, seed=3))
        store.save(start(self.whole, 1001), folder / "known.parquet")
        store.save(self.whole, folder / "whole.parquet")
        self.file = folder / "rule.py"
        self.file.write_text(RULE)

    def run(self, name: str, *more: str, fee: str = "0.001") -> Result:
        places = ("--market", "known.parquet", "--ledger", "study.ledger", "--report", name)
        given = [str(self.folder / part) if "." in part else part for part in places]
        costs = ("--fee", fee, "--spread", "0", "--slippage", "0")
        return run("run", str(self.file), *given, *costs, *more)

    def final(self) -> tuple[str, str]:
        return "--final", str(self.folder / "whole.parquet")


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def changed(desk: Desk, **parts: object) -> Path:
    """A report whose verdict somebody edited."""
    desk.run("true.json")
    content = json.loads((desk.folder / "true.json").read_text(encoding="utf-8"))
    content["verdict"] |= parts
    file = desk.folder / "edited.json"
    file.write_text(json.dumps(content), encoding="utf-8")
    return file


def test_a_run_leaves_a_report_that_can_be_read(desk: Desk) -> None:
    done = desk.run("first.json", "--seed", "7", "--json")
    assert done.exit_code == 0, done.output
    found = Report.read(desk.folder / "first.json")
    assert found.verdict == Judgement.model_validate_json(done.output)
    assert (found.version, found.seed, found.market.bars) == (1, 7, 1001)
    shown = run("report", str(desk.folder / "first.json"))
    assert shown.exit_code == 0, shown.output
    for part in (
        "(synthetic)",
        "1001 bars from 2000-01-03",
        "Verdict: consistent with luck",
        "Costs: fee 0.001, spread 0, slippage 0",
        "Final period: never opened",
        "Seed 7, commit",
    ):
        assert part in shown.output
    again = run("report", str(desk.folder / "first.json"), "--json")
    assert Report.model_validate_json(again.output) == found


def test_a_second_opening_of_the_final_period_is_marked(desk: Desk) -> None:
    desk.run("first.json", *desk.final())
    first = run("report", str(desk.folder / "first.json")).output
    assert re.search(r"Final period: last opened on \d{4}-\d\d-\d\d \d\d:\d\d UTC\n", first)
    desk.run("second.json", *desk.final())
    second = run("report", str(desk.folder / "second.json")).output
    assert "NOT FOR THE FIRST TIME: 1 times before, 100% of its bars had been used" in second


def test_a_report_that_cannot_be_written_does_not_open_the_final_period(desk: Desk) -> None:
    (desk.folder / "old.json").write_text("mine")
    for name in ("old.json", "missing/new.json"):
        refused = desk.run(name, *desk.final())
        assert refused.exit_code == 1
        assert "is there already, or its folder is missing" in refused.output
    assert (desk.folder / "old.json").read_text() == "mine"
    assert not (desk.folder / "study.ledger").exists()


def test_where_there_is_no_verdict_the_report_has_none(desk: Desk) -> None:
    desk.run("free.json", fee="0")
    desk.file.write_text(FAILS)
    desk.run("fails.json")
    for name, reason in (("free.json", Reason.NO_COSTS), ("fails.json", Reason.UNCHECKABLE)):
        found = Report.read(desk.folder / name)
        assert isinstance(found.verdict, NoVerdict)
        assert found.verdict.reason is reason
        assert f"No verdict: {reason}" in run("report", str(desk.folder / name)).output


def test_a_run_that_fails_leaves_no_report(desk: Desk) -> None:
    desk.file.write_text(RULE.replace("return ", "return 9 + "))
    assert desk.run("none.json").exit_code == 1
    assert not (desk.folder / "none.json").exists()


def test_what_a_strategy_says_when_it_fails_stays_out(desk: Desk) -> None:
    desk.file.write_text(FAILS)
    assert "close was" in desk.run("fails.json").output
    content = (desk.folder / "fails.json").read_text(encoding="utf-8")
    assert "close was" not in content
    assert "C:/" not in content


def test_no_price_and_no_series_is_in_a_report(desk: Desk) -> None:
    desk.run("first.json", *desk.final())
    content = (desk.folder / "first.json").read_text(encoding="utf-8")
    bars = desk.whole.bars
    numbers = {float(number) for number in re.findall(r"-?\d+\.\d+(?:e-?\d+)?", content)}
    assert not numbers & {float(p) for row in (bars.open, bars.close, bars.high) for p in row}
    lists = re.findall(r"\[[^\[\]{}]*\]", content)
    assert lists == [], "a report lists methods and steps, and no numbers"
    assert len(content) < 5000
    assert str(desk.folder.name) not in content


@pytest.mark.parametrize(
    ("parts", "problem"),
    [
        ({"conclusion": "not explained by luck alone"}, "conclusion does not follow"),
        ({"disagreement": True}, "do not disagree"),
        ({"returns": 499}, "less than 500"),
        ({"costs": {"fee": 0, "spread": 0, "slippage": 0}}, "without costs"),
        ({"methods": []}, "is missing"),
        ({"final_opened": "2026-01-01T00:00:00Z"}, "is missing"),
        ({"advice": "x"}, "Extra inputs"),
    ],
)
def test_a_report_that_contradicts_itself_is_refused(
    desk: Desk, parts: dict[str, Any], problem: str
) -> None:
    refused = run("report", str(changed(desk, **parts)))
    assert refused.exit_code == 1
    assert problem in refused.output


@pytest.mark.parametrize(
    ("name", "problem"),
    [
        ("value", "does not follow from its value"),
        ("decides", "does not follow"),
        ("name", "not the"),
    ],
)
def test_a_method_cannot_be_edited_alone(desk: Desk, name: str, problem: str) -> None:
    desk.run("first.json")
    methods = Report.read(desk.folder / "first.json").model_dump(mode="json")["verdict"]["methods"]
    methods[0][name] = {"value": 0.001, "decides": False, "name": "new data"}[name]
    refused = run("report", str(changed(desk, methods=methods)))
    assert problem in refused.output


def test_other_files_are_refused(tmp_path: Path) -> None:
    file = tmp_path / "file.json"
    for content, problem in (
        (b"{", "is no report"),
        (b'{"version": 2}', "version: Input should be 1"),
        (b"\xff\xfe", "is no report"),
        (b" " * (MAX_BYTES + 1), "too large"),
    ):
        file.write_bytes(content)
        refused = run("report", str(file))
        assert refused.exit_code == 1
        assert problem in refused.output


def test_a_file_cannot_give_orders_to_the_terminal(desk: Desk) -> None:
    shown = run("report", str(changed(desk, strategy="x\x1b[2Jy")))
    assert shown.exit_code == 0
    assert "\x1b" not in shown.output
    assert "x?[2Jy" in shown.output


def test_the_commit_is_the_one_of_fluke_and_not_of_the_current_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git = shutil.which("git")
    assert git is not None
    subprocess.run([git, "init", "-q", str(tmp_path)], check=True)  # noqa: S603
    monkeypatch.chdir(tmp_path)
    assert re.fullmatch(r"[0-9a-f]{40}", provenance.collect().commit or "")
    installed = tmp_path / "provenance.py"
    monkeypatch.setattr(provenance, "__file__", str(installed))
    origin = provenance.collect()
    assert (origin.commit, origin.modified) == (None, False)


def test_the_function_makes_what_the_command_writes(tmp_path: Path) -> None:
    prices = market(World(weather=Weather.CLUSTERS, bars=600, seed=1))
    written = report(prices, NoVerdict(reason=Reason.NO_COSTS, detail="every trade was free"), 2)
    written.write(tmp_path / "a.json")
    with pytest.raises(FileExistsError):
        written.write(tmp_path / "a.json")
    assert Report.read(tmp_path / "a.json") == written
