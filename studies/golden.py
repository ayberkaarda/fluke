"""Writes the golden vectors for the lab: uv run python -m studies.golden

Each file in `golden` has questions with the answers of this package. The engine of the lab has to
give the same ones. What is compared to the last bit, and what within a tolerance, is stated in
docs/methods/browser-engine.md. All prices are synthetic.
"""

import dataclasses
import json
import math
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import numpy as np

from fluke.compiled import Floats, thread_limit
from fluke.data import tables
from fluke.data.bars import Bars, Market, Origin
from fluke.data.checks import guess_calendar, inspect, moment
from fluke.data.nulls import permuted
from fluke.data.synthetic import PlantedSignal, SignalKind, Weather, World, market
from fluke.engine.costs import CostModel
from fluke.engine.run import Metrics, _measured, checksums
from fluke.honesty.dependence import block_length, group_count, group_sums, student_quantile
from fluke.honesty.final import MIN_FINAL_RETURNS, FinalResults, open_final_period
from fluke.honesty.leakage import Leak, LeakReport, look_for_leaks
from fluke.honesty.ledger import Ledger
from fluke.honesty.sharpe import NORMAL, record
from fluke.honesty.verdict import Judgement, Step, Verdict, audit, luck_tests
from fluke.strategies import BandReversal, Breakouts, CoinFlips, Crossings, Momentum

FOLDER: Final = Path(__file__).parent.parent / "golden"

type Json = Any
type Rule = dict[str, Json]
"""A rule as the lab writes it: `Rule` in lab/src/engine/api.ts."""


@dataclass(frozen=True)
class LabRules:
    """The rules of the lab as one strategy."""

    rules: tuple[tuple[tuple[str, Json], ...], ...]
    name: str = "lab"

    @classmethod
    def of(cls, rules: list[Rule]) -> "LabRules":
        """From the notation of the lab."""
        return cls(tuple(tuple(rule.items()) for rule in rules))

    @property
    def variants(self) -> int:
        """One for each rule."""
        return len(self.rules)

    def signals(self, bars: Bars, first: int, last: int) -> Floats:
        """One row for each rule."""
        return np.concatenate([_signals(dict(rule), bars) for rule in self.rules[first:last]])


def _signals(rule: Rule, bars: Bars) -> Floats:
    """A rule that peeks gets the signal of the next bar, as long as there is one."""
    match rule["family"]:
        case "crossings":
            row = Crossings(((rule["short"], rule["long"]),)).signals(bars, 0, 1)
        case "momentum":
            row = Momentum((rule["bars"],)).signals(bars, 0, 1)
        case "breakouts":
            row = Breakouts((rule["bars"],)).signals(bars, 0, 1)
        case "band-reversal":
            row = BandReversal(((rule["bars"], rule["width"]),)).signals(bars, 0, 1)
        case "coin-flips":
            coin = rule["coin"]
            row = CoinFlips(coin + 1, rule["hold"], rule["seed"]).signals(bars, coin, coin + 1)
        case other:
            raise ValueError(f"There is no family {other}")
    if rule.get("peek"):
        row = np.concatenate([row[:, 1:], row[:, -1:]], axis=1)
    return row


def grid() -> list[Rule]:
    """Rules of all families, short and long."""
    crossings = [(1, 2), (3, 40), (5, 50), (10, 100), (30, 200)]
    bands = [(2, 0.5), (10, 1), (20, 1.5), (50, 2), (200, 2.5)]
    return [
        *({"family": "crossings", "short": short, "long": long} for short, long in crossings),
        *({"family": "momentum", "bars": bars} for bars in (1, 5, 20, 60, 200)),
        *({"family": "breakouts", "bars": bars} for bars in (1, 10, 55, 200)),
        *({"family": "band-reversal", "bars": bars, "width": width} for bars, width in bands),
        *coins(5, hold=21, seed=7),
    ]


def coins(count: int, *, hold: int, seed: int) -> list[Rule]:
    """The first coins of a seed."""
    return [
        {"family": "coin-flips", "hold": hold, "seed": seed, "coin": coin} for coin in range(count)
    ]


def lab_world(
    weather: str, seed: int, old: int, new: int, signal: tuple[str, int, float] | None = None
) -> Json:
    """A market as the lab asks for it: `World` in lab/src/engine/api.ts."""
    world: Json = {"weather": weather, "seed": seed, "searchReturns": old, "finalReturns": new}
    if signal is not None:
        world["signal"] = dict(zip(("kind", "bars", "sharpe"), signal, strict=True))
    return world


def make(world: Json) -> Market:
    """The market of this package for it, old and new data together."""
    signal = world.get("signal")
    return market(
        World(
            weather=Weather(world["weather"]),
            bars=world["searchReturns"] + world["finalReturns"] + 1,
            seed=world["seed"],
            volatility=world.get("volatility", 0.01),
            signal=signal and PlantedSignal(**{**signal, "kind": SignalKind(signal["kind"])}),
        )
    )


def known(whole: Market, world: Json) -> Market:
    """The part in which rules are searched."""
    return dataclasses.replace(whole, bars=whole.bars[: world["searchReturns"] + 1], truth=None)


WORLDS: Final = (
    lab_world("random-walk", 0, 756, 504),
    lab_world("random-walk", 2**53 - 1, 756, 0, ("hidden", 1, 1.0)),
    lab_world("clusters", 1, 756, 504, ("momentum", 5, 3.0)),
    lab_world("heavy-tails", 2, 756, 504, ("reversal", 3, 2.0)),
    lab_world("regimes", 3, 756, 504, ("periods", 21, 1.5)),
)
COSTS: Final = {"fee": 0.001, "spread": 0.0004, "slippage": 0.1}
CHEAP: Final = {"fee": 0.0002, "spread": 0.0002, "slippage": 0.0}


def plain(value: Json) -> Json:
    """The same for JSON, which has no NaN."""
    if isinstance(value, np.ndarray):
        return [plain(x) for x in value.tolist()]
    if isinstance(value, np.generic):
        return plain(value.item())
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {key: plain(part) for key, part in value.items()}
    if isinstance(value, list | tuple):
        return [plain(part) for part in value]
    return value


def random_numbers() -> Json:
    """The first numbers of some seeds."""
    found = []
    for seeds in ([0], [7, 3], [2**32 + 5], [2**53 - 1, 2**32 - 1]):

        def new(seeds: list[int] = seeds) -> np.random.Generator:
            return np.random.default_rng(seeds)

        child = np.random.Generator(np.random.PCG64(np.random.SeedSequence(seeds[0]).spawn(4)[3]))
        mixed = new()
        found.append(
            {
                "seeds": seeds,
                "uniform": new().random(20),
                "child": child.random(5),
                "below": new().integers(0, 1000, 21),
                # A draw of 32 bits leaves the other half for the next one.
                "mixed": [mixed.integers(0, 3), mixed.random(), mixed.integers(0, 3)],
                "normal": new().standard_normal(2000),
                "student": new().standard_t(4, 500),
                "shuffled": new().permutation(np.arange(100)),
                "spread": {
                    str(groups): new().multinomial(groups, np.full(groups, 1 / groups), 20)
                    for groups in (8, 64)
                },
            }
        )
    return found


def distributions() -> Json:
    """The normal distribution and the one of Student."""
    places = [-9.5, -4, -2.5, -1, -0.1, 0, 0.3, 1.7, 2.4999, 2.5, 3, 6]
    shares = [1e-300, 1e-9, 0.01, 0.3, 0.5, 0.6, 0.95, 0.999, 1 - 1e-12]
    return {
        "normal": [[x, NORMAL.cdf(x)] for x in places],
        "quantile": [[p, NORMAL.inv_cdf(p)] for p in shares],
        "student": [[p, n, student_quantile(p, n)] for p in (0.6, 0.95) for n in (7, 15, 63)],
    }


def markets() -> Json:
    """The closes of worlds, and the same returns in another order."""
    found = []
    for world in WORLDS:
        whole = make(world)
        found.append(
            {
                "world": world,
                "close": whole.bars.close,
                "volume": whole.bars.volume[:20],
                "firstTime": _milliseconds(whole.bars)[0],
                "lastTime": _milliseconds(whole.bars)[-1],
                "shuffled": permuted(known(whole, world), 5).bars.close[:200],
            }
        )
    return found


def _milliseconds(bars: Bars) -> Floats:
    return bars.time.astype(np.int64) / 1000


def _metrics(metrics: Metrics) -> list[Json]:
    count = len(metrics.sharpe)
    names = {
        "totalReturn": metrics.total_return,
        "annualReturn": metrics.annual_return,
        "annualVolatility": metrics.annual_volatility,
        "sharpe": metrics.sharpe,
        "maxDrawdown": metrics.max_drawdown,
        "annualTurnover": metrics.annual_turnover,
        "exposure": metrics.exposure,
        "costs": metrics.costs,
        "ruined": metrics.ruined,
    }
    return [{name: values[row] for name, values in names.items()} for row in range(count)]


def runs() -> Json:
    """Every kind of rule in every kind of market: its signals as a checksum, and its results."""
    found = []
    rules = [
        *grid(),
        *({**rule, "peek": True} for rule in grid() if rule["family"] != "coin-flips"),
    ]
    for number in range(len(WORLDS)):
        prices = known(make(WORLDS[number]), WORLDS[number])
        signals = LabRules.of(rules).signals(prices.bars, 0, len(rules))
        costs = CostModel(**COSTS)
        rates = costs.rates(prices.bars.close)
        metrics, _, rows = _measured(signals, prices.bars.returns(), rates, prices.bars_per_year)
        found.append(
            {
                "market": number,
                "rules": rules,
                "costs": COSTS,
                "rates": rates[:60],
                "trials": [key.hex() for key in checksums(signals)],
                "metrics": _metrics(metrics),
                "firstSums": rows[:, 0],
                "deviations": rows[:, -1],
            }
        )
    return found


def positions() -> Json:
    """Positions of any size, and a loss of everything. The signals come from the seed."""
    found = []
    for seed, scale in ((1, 1.0), (2, 0.01), (3, 1.0)):
        prices = known(make(WORLDS[3]), WORLDS[3])
        close = prices.bars.close[:400].copy()
        if seed == 3:
            close[200:] *= 3.0  # A short position of 1 loses more than there is.
        row = (np.random.default_rng(seed).random(400) * 2 - 1) * scale
        row[199] = -1.0
        costs = CostModel(**COSTS).rates(close)
        returns = close[1:] / close[:-1] - 1
        metrics, net, rows = _measured(row[None, :], returns, costs, 252.0, keep=True)
        found.append(
            {
                "seed": seed,
                "scale": scale,
                "jump": seed == 3,
                "net": net[0],
                "metrics": _metrics(metrics)[0],
                "sums": rows[0],
            }
        )
    return found


def statistics() -> Json:
    """The tests on their own, for rules of the whole grid."""
    found = []
    for number in range(len(WORLDS)):
        prices = known(make(WORLDS[number]), WORLDS[number])
        rules = grid()
        signals = LabRules.of(rules).signals(prices.bars, 0, len(rules))
        rates = CostModel(**CHEAP).rates(prices.bars.close)
        _, net, _ = _measured(signals, prices.bars.returns(), rates, 252.0, keep=True)
        tests = luck_tests(net, seed=number)
        found.append(
            {
                "market": number,
                "rules": rules,
                "costs": CHEAP,
                "seed": number,
                "records": [
                    {
                        "blockLength": block_length(row),
                        "groupCount": group_count(row),
                        "sums": group_sums(row[None, :], 8)[0],
                        **_record(row),
                    }
                    for row in net
                ],
                "effectiveTrials": tests.effective_trials,
                "expectedMaximum": tests.expected_maximum,
                "deflated": tests.deflated,
                "reality": tests.reality,
                "overfitting": tests.overfitting,
            }
        )
    return found


def _record(row: Floats) -> Json:
    if not row.any():
        return {}  # The rule did nothing, so there is nothing to describe.
    found = record(row)
    return {
        "sharpe": found.sharpe,
        "skew": found.skew,
        "kurtosis": found.kurtosis,
        "groups": found.groups,
        "groupError": found.group_error,
        "above": found.probability_above(0.02),
        "reach": found.reach(0.9),
    }


def leaks() -> Json:
    """What the detector says about rules with and without the mistake."""
    honest = grid()
    peeking = [{**rule, "peek": True} for rule in honest if rule["family"] != "coin-flips"]
    found = []
    for number, rules in ((0, honest), (2, peeking), (3, honest[:3] + peeking[5:7])):
        prices = known(make(WORLDS[number]), WORLDS[number])
        report = look_for_leaks(LabRules.of(rules), prices.bars)
        found.append({"market": number, "rules": rules, "report": _leak_report(report)})
    return found


def _leak_report(report: LeakReport) -> Json:
    def leak(one: Leak | None) -> Json:
        return one and {
            "method": one.method,
            "rule": one.variant,
            "bar": one.bar,
            "known": one.known,
            "size": one.size,
        }

    return {
        "outcome": report.outcome,
        "first": leak(report.first),
        "largest": leak(report.largest),
        "changes": report.changes,
    }


def studies() -> Json:
    """Whole studies: several questions one after the other, all with the same ledger."""
    skill = lab_world("clusters", 0, 1500, 1000, ("momentum", 5, 4.0))
    strong, weak = (
        lab_world("clusters", seed, 756, 150, ("momentum", 5, sharpe))
        for seed, sharpe in ((0, 6.0), (1, 4.0))
    )
    luck = lab_world("random-walk", 4, 756, 504)
    other = lab_world("heavy-tails", 5, 756, 504)
    short = lab_world("random-walk", 6, 400, 200)
    momentum = [{"family": "momentum", "bars": bars} for bars in range(1, 21)]
    free = {"fee": 0.0, "spread": 0.0, "slippage": 0.0}
    peek = {"family": "crossings", "short": 3, "long": 40, "peek": True}
    plans = {
        "skill": [(skill, momentum, CHEAP, True), (skill, momentum, CHEAP, False)],
        "a hundred coins": [(luck, coins(100, hold=5, seed=0), COSTS, True)],
        "a builder": [
            (luck, grid()[:3], CHEAP, False),
            (luck, grid(), CHEAP, False),
            (other, grid()[5:16], COSTS, False),
            (luck, grid()[5:8], COSTS, True),
            (luck, grid()[8:20], COSTS, False),
            (luck, grid()[5:8], COSTS, True),
        ],
        "a rule that peeks": [
            (luck, [peek, {**peek, "short": 5}], COSTS, True),
            (luck, [{**peek, "peek": False}], COSTS, True),
        ],
        "refused": [(short, momentum, COSTS, True), (luck, momentum, free, True)],
        # A part of the new data was searched before, as the end of a longer market.
        "a longer market first": [
            (lab_world("random-walk", 4, 900, 360), grid()[:3], COSTS, False),
            (luck, grid()[:3], COSTS, True),
        ],
        "new data of two markets": [
            (strong, momentum[:3], CHEAP, True),
            (weak, momentum[:3], CHEAP, True),
            (strong, momentum[3:6], CHEAP, False),
        ],
        "other costs in between": [
            (luck, coins(20, hold=2, seed=1), COSTS, False),
            (luck, coins(20, hold=2, seed=1), CHEAP, False),
            (luck, grid()[:3], COSTS, False),
        ],
        "as short as it may be": [
            (lab_world("clusters", 7, 499, 100), momentum[:3], CHEAP, True),
            (lab_world("clusters", 8, 500, 99), momentum[:3], CHEAP, True),
            (lab_world("clusters", 9, 500, 100), momentum[:3], CHEAP, True),
        ],
        "nothing is left": [(luck, momentum[:1], {**free, "fee": 0.5}, True)],
    }
    return [
        {"name": name, "audits": _audits([_question(*question) for question in plan])}
        for name, plan in plans.items()
    ]


def _question(world: Json, rules: list[Rule], costs: Json, final: bool) -> Json:
    return {"world": world, "rules": rules, "costs": costs, "openFinal": final}


def _audits(questions: list[Json]) -> list[Json]:
    found = []
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "study.ledger")
        for question in questions:
            whole = make(question["world"])
            prices = known(whole, question["world"])
            verdict = audit(
                prices,
                LabRules.of(question["rules"]),
                CostModel(**question["costs"]),
                ledger,
                final=whole if question["openFinal"] and _is_enough(whole, prices) else None,
            )
            answer = {"verdict": _verdict(verdict), "trials": ledger.trials()}
            found.append({**question, "answer": answer})
    return found


def _is_enough(whole: Market, prices: Market) -> bool:
    """The lab does not open new data that are too short. Python would call it an error."""
    return len(whole.bars) - len(prices.bars) >= MIN_FINAL_RETURNS


def _verdict(verdict: Verdict) -> Json:
    def step(one: Step) -> Json:
        sides = (one.before, one.after)
        before, after = (side and side.model_dump() for side in sides)
        return {"name": one.name, "before": before, "after": after}

    steps = [step(one) for one in verdict.steps]
    if not isinstance(verdict, Judgement):
        return {"kind": verdict.kind, "reason": verdict.reason, "steps": steps}
    return {
        "kind": verdict.kind,
        "conclusion": verdict.conclusion,
        "variant": verdict.variant,
        "methods": [
            {
                "name": method.name,
                "value": method.value,
                "threshold": method.threshold,
                "againstLuck": method.against_luck,
                "decides": method.decides,
            }
            for method in verdict.methods
        ],
        "disagreement": verdict.disagreement,
        "steps": steps,
        "returns": verdict.returns,
        "trials": verdict.trials,
        "effectiveTrials": verdict.effective_trials,
        "finalKnown": verdict.final_known,
        "finalEarlier": verdict.final_openings_before,
    }


def finals() -> Json:
    """One rule in the new data."""
    found = []
    with tempfile.TemporaryDirectory() as folder:
        free = {"fee": 0.0, "spread": 0.0, "slippage": 0.0}
        for number, variant, costs in (
            *((0, 1, COSTS), (2, 6, COSTS), (3, 15, COSTS), (4, 20, COSTS)),
            (0, 5, {**free, "fee": 0.5}),  # The first full turn costs everything.
        ):
            world = WORLDS[number]
            whole = make(world)
            ledger = Ledger.new(Path(folder) / f"{number} {variant}.ledger")
            strategy = LabRules.of(grid())
            opened: FinalResults = open_final_period(
                whole, world["searchReturns"] + 1, strategy, variant, CostModel(**costs), ledger
            )
            found.append(
                {
                    "market": number,
                    "rule": grid()[variant],
                    "costs": costs,
                    "returns": opened.returns,
                    "value": opened.value,
                }
            )
    return found


def recipe(kind: str, seed: int, rows: int) -> Floats:
    """Closes for a file, made of uniform numbers with + - * and / only.

    So the lab can make the same file to the last bit, and it needs no room here. They have what
    made-up markets do not: ties, stretches without a move, jumps, and moves that ruin a rule.
    """
    random = np.random.default_rng([seed, rows])
    closes = [100.0]
    for t in range(1, rows):
        u, v = random.random(2).tolist()
        last, move = closes[-1], (u - 0.5) * 0.03
        match kind:
            case "ticks":
                new = last + math.floor(u * 3 - 1) * 0.25
            case "still":
                new = last if v < 0.8 else last * (1 + move)
            case "jumps":
                new = last * (1 + move) * (1 if v > 0.01 else 300 if v < 0.005 else 1 / 300)
            case "turns":
                new = last * (1.01 if t % 2 else 0.99)
            case "trend":
                new = last * (1.002 + move)
            case "flat":
                new = 100.0 if t < rows * 0.7 else 100.0 + t % 7
            case "leap":  # A rise, a short fall, and then three times the price at once.
                at = t / rows
                if at >= 0.575 > (t - 1) / rows:
                    new = last * 3
                else:
                    new = last * (0.99 if 0.56 < at < 0.575 else 1.006 + move)
            case other:
                raise ValueError(f"There is no recipe {other}")
        closes.append(min(max(new, 1.0), 1e60))
    return np.array(closes)


KINDS: Final = ("ticks", "still", "jumps", "turns", "trend", "flat", "leap")


def _file(made: Json) -> tuple[Market, int]:
    """A market as the lab makes it of a file: the last 40 % are new, if they are enough."""
    closes = recipe(made["kind"], made["seed"], made["rows"]).tolist()
    days = np.arange(len(closes)) + np.datetime64("2001-01-01")
    text = "date,close\n" + "".join(
        f"{day},{close!r}\n" for day, close in zip(days, closes, strict=True)
    )
    bars, _ = tables.parse(text.encode())
    years = float((bars.time[-1] - bars.time[0]) / tables.YEAR)
    whole = Market(
        name="file", bars=bars, bars_per_year=(len(bars) - 1) / years, origin=Origin(source="file")
    )
    fresh = math.floor(len(bars) * 0.4)
    return whole, len(bars) - (fresh if fresh >= MIN_FINAL_RETURNS else 0)


class _Dice:
    """Draws questions. What is common in practice comes often, and the limits come, too."""

    def __init__(self, *seed: int) -> None:
        self._random = np.random.default_rng(seed)

    def among(self, first: int, last: int) -> int:
        return int(self._random.integers(first, last + 1))

    def pick(self, *choices: Json) -> Json:
        return choices[self.among(0, len(choices) - 1)]

    def chance(self, share: float) -> bool:
        return bool(self._random.random() < share)

    def rule(self, bars: int, *, coin: bool) -> Rule:
        longest = min(1000, max(3, self.pick(5, 30, 30, 200, bars + 5)))
        family = self.pick("crossings", "momentum", "breakouts", "band-reversal", "coin-flips")
        if family == "coin-flips" and coin:
            seed = self.pick(self.among(0, 5), 2**53 - 1)
            hold = self.among(1, longest)
            return {"family": family, "hold": hold, "seed": seed, "coin": self.among(0, 30)}
        if family == "crossings":
            long = self.among(2, longest)
            return {"family": family, "short": self.among(1, long - 1), "long": long}
        if family == "band-reversal":
            width = self.pick(0.01, 0.5, 1.0, 1.5, 2.0, 100.0)
            return {"family": family, "bars": self.among(2, longest), "width": width}
        return {"family": self.pick("momentum", "breakouts"), "bars": self.among(1, longest)}

    def rules(self, bars: int) -> list[Rule]:
        peeks = self.chance(0.08)
        # What is left of a coin without a mistake that it cannot make is another try in Python.
        rules = [self.rule(bars, coin=not peeks) for _ in range(self.pick(1, 1, 2, 5, 12))]
        if peeks:
            rules = [{**rule, "peek": True} if self.chance(0.5) else rule for rule in rules]
        return rules + rules[:2] if self.chance(0.15) else rules

    def costs(self) -> Json:
        fee, spread, slippage = self.pick(
            (0.0, 0.0, self.pick(0.1, 1.0, 10.0)),
            (self.pick(0.5, 0.3), self.pick(0.5, 0.0), 0.0),
            (1e-300, 0.0, 0.0),
            (0.0, 0.0, 0.0),
            *((self.pick(0.0, 1e-4, 1e-3), self.pick(2e-4, 4e-4), self.pick(0.0, 0.1)),) * 6,
        )
        return {"fee": fee, "spread": spread, "slippage": slippage}

    def market(self) -> Json:
        if self.chance(0.5):
            rows = self.pick(self.among(5, 300), 834, 836, 1000, *(self.among(840, 1800),) * 4)
            return {"kind": self.pick(*KINDS), "seed": self.among(0, 1000), "rows": rows}
        old = self.pick(499, 500, 501, 512, 640, self.among(2, 700), *(self.among(500, 1500),) * 4)
        new = self.pick(0, 99, 100, 101, *(self.among(100, 500),) * 3)
        world = lab_world(self.pick(*Weather).value, self.among(0, 2**53 - 1), old, new)
        world["volatility"] = self.pick(0.01, 0.01, 0.02, 1e-6)
        if self.chance(0.6):
            kind = self.pick(*SignalKind).value
            bars = 1 if kind == "hidden" else self.pick(1, 2, 5, 30)
            world["signal"] = {"kind": kind, "bars": bars, "sharpe": self.pick(1.0, 3.0, 6.0, 20.0)}
        return world


RANDOM: Final = 130
"""Random studies in the file."""


def random_studies(count: int = RANDOM) -> Json:
    """A few hundred questions that nobody has chosen, but for the first one.

    Every study has a seed of its own, so the first ones can be made without the others.
    """
    with thread_limit(1):  # See `code`.
        return [_same_at_every_bar(), *(_random_study(_Dice(5, i)) for i in range(1, count))]


def _same_at_every_bar() -> Json:
    """A rule that peeks earns the same at every bar, which leaves no Sharpe ratio."""
    peek = {"family": "momentum", "bars": 1, "peek": True}
    return _short_study([{"kind": "turns", "seed": 0, "rows": 1000}], [(0, [peek], CHEAP, True)])


def _random_study(dice: _Dice) -> Json:
    given = [dice.market() for _ in range(dice.among(1, 2))]
    questions = []
    for _ in range(dice.among(1, 4)):
        number = dice.among(0, len(given) - 1)
        known_bars = _source(given[number])[1]
        questions.append((number, dice.rules(known_bars), dice.costs(), dice.chance(0.6)))
    return _short_study(given, questions)


def _source(given: Json) -> tuple[Market, int]:
    """A made-up market or a file, and how many of its bars are old."""
    return _file(given) if "kind" in given else (make(given), given["searchReturns"] + 1)


def _short_study(given: list[Json], questions: list[tuple[int, list[Rule], Json, bool]]) -> Json:
    made = [_source(one) for one in given]
    audits: list[Json] = []
    with tempfile.TemporaryDirectory() as folder:
        ledger = Ledger.new(Path(folder) / "study.ledger")
        for number, rules, costs, opens in questions:
            whole, old = made[number]
            prices = dataclasses.replace(whole, bars=whole.bars[:old], truth=None)
            final = whole if opens and _is_enough(whole, prices) else None
            verdict = audit(prices, LabRules.of(rules), CostModel(**costs), ledger, final=final)
            question = {"market": number, "rules": rules, "costs": costs, "openFinal": opens}
            answer = {**_short(verdict), "trials": ledger.trials()}
            audits.append({**question, "answer": answer})
    return {"markets": given, "audits": audits}


def _short(verdict: Verdict) -> Json:
    """A verdict without what follows from the rest."""
    answer = _verdict(verdict)
    after = [step["after"] and step["after"]["value"] for step in answer["steps"]]
    if not isinstance(verdict, Judgement):
        return {"reason": answer["reason"], "after": after}
    return {
        "conclusion": answer["conclusion"],
        "variant": answer["variant"],
        "methods": [[method["name"], method["value"]] for method in answer["methods"]],
        "after": after,
        "effectiveTrials": answer["effectiveTrials"],
        "final": [answer["finalKnown"], answer["finalEarlier"]],
    }


GOOD: Final = {
    "days": "Date,Open,High,Low,Close,Volume\n2024-01-01,1,2,1,1.5,10\n2024-01-02,1.5,2,1,2,\n"
    "2024-01-05,2,2,2,2,7\n",
    "semicolons, spaces and no volume": "time ; close\r\n2024-01-01 10:00;1.5\r\n"
    "2024-01-01T11:00Z; 2e0\r\n\r\n2024-01-01T13:00+01:00;+2.5\r\n",
    "milliseconds": "timestamp,close\n1704067200000,100\n1704070800000,101\n1704078000000,.5e2\n",
    "microseconds": "timestamp,close\n1704067200000000,100\n1704070800000001,101\n",
    "newest first": "date,close\n20240103,3\n20240102,2\n20240101,1\n",
    "microseconds that are no whole milliseconds": "timestamp,close\n"
    + "".join(f"{1234567890123457 + 61_000_007 * row},{row + 1}\n" for row in range(60)),
    "a line twice": "date,close\n2024-01-01,1\n2024-01-02,2\n2024-01-02,2.0\n2024-01-03,3\n",
    "quotes": '"date","close","note"\n2024-01-01,"1","a ""b"", c"\n2024-01-02,"2","two\nlines"\n',
    "a jump": "date,close\n"
    + "".join(
        f"2024-{1 + day // 28:02}-{1 + day % 28:02},{100 + day % 2 + 300 * (day > 40)}\n"
        for day in range(80)
    ),
    "workdays with a holiday": "date,close\n"
    + "".join(
        f"2024-01-{day:02},{day}\n" for day in range(1, 31) if day % 7 not in (6, 0) and day != 17
    ),
}
BAD: Final = {
    "empty": "",
    "no close": "date,price\n2024-01-01,1\n",
    "two closes": "date,close,Close\n2024-01-01,1,1\n",
    "one row": "date,close\n2024-01-01,1\n",
    "values": "date,close\n2024-01-01,1\n2024-01-02,x\n2024-13-01,2\n2024-01-04,1,2\n5,nan\n",
    "too large a number": "date,close\n2024-01-01,1\n2024-01-02,1e999\n",
    "prices": "date,close,high,low\n2024-01-01,1,2,1\n2024-01-02,-1,2,1\n2024-01-03,3,2,1\n"
    "2024-01-04,1,2,0\n",
    "newest first with a bad time": "date,close\n"
    + "".join(f"2024-01-{day:02},5\n" for day in range(28, 0, -1))
    + "oops,5\n",
    "two forms of a time in one": "date,close\n2024-01-01T1000:00,1\n2024-01-01T10:0000,1\n"
    "0001-01-01T00:30+01:00,1\n2024-01-01T10:00:00,1\n2024-01-01T100100,1\n",
    "a leap": "date,close\n2024-01-01,1\n2024-01-02,1001\n2024-01-03,1001\n",
    "order": "date,close\n2024-01-01,1\n2024-01-03,1\n2024-01-02,1\n2024-01-04,1\n2024-01-04,2\n",
    "open quotes": 'date,close\n2024-01-01,"1\n2024-01-02,2\n',
    "a sign after quotes": 'date,close\n2024-01-01,"1"2\n',
    "a long line": f"date,close,note\n2024-01-01,1,{'x' * 4001}\n",
    "many columns": f"date,close{',x' * 63}\n",
}


def files() -> Json:
    """CSV files, and what is read or refused."""
    found: list[Json] = []
    for name, text in GOOD.items():
        bars, findings = tables.parse(text.encode())
        findings = [*findings, *inspect(bars, guess_calendar(bars))]
        epoch = moment(np.datetime64(0, "us"))
        found.append(
            {
                "name": name,
                "text": text,
                "times": _milliseconds(bars),
                "closes": bars.close,
                "findings": [
                    [finding.kind, (finding.time - epoch).total_seconds() * 1000]
                    for finding in findings
                ],
            }
        )
    for name, text in BAD.items():
        try:
            tables.parse(text.encode())
        except tables.TableError as error:
            lines = sorted({problem.line for problem in error.problems})
            found.append({"name": name, "text": text, "wrongLines": lines})
        else:
            raise AssertionError(f"The file with {name} was read")
    return found


FILES: Final[dict[str, Callable[[], Json]]] = {
    "random": random_numbers,
    "distributions": distributions,
    "markets": markets,
    "runs": runs,
    "positions": positions,
    "statistics": statistics,
    "leaks": leaks,
    "finals": finals,
    "studies": studies,
    "random-studies": random_studies,
    "files": files,
}


def code(name: str) -> str:
    """The content of one file, with one line for each question.

    The questions are small. Many threads would mostly wait for each other, most of all on a busy
    computer, and the answers are the same.
    """
    with thread_limit(1):
        cases = plain(FILES[name]())
    if isinstance(cases, dict):
        return json.dumps(cases) + "\n"
    return "[\n" + ",\n".join(json.dumps(case) for case in cases) + "\n]\n"


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    for file in FILES:
        (FOLDER / f"{file}.json").write_text(code(file), encoding="utf-8", newline="\n")
