"""The engine once more, slow and plain, straight from the definitions.

It keeps whole curves and lists, uses no code of the fast engine, and must agree with it.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass
class PlainResult:
    log_growth: float
    annual_return: float
    annual_volatility: float
    sharpe: float
    max_drawdown: float
    annual_turnover: float
    exposure: float
    costs: float
    ruined: bool


def usual_move(close: Sequence[float], t: int) -> float:
    changes = [close[i] / close[i - 1] - 1 for i in range(1, t + 1)][-20:]
    return math.sqrt(math.fsum(c * c for c in changes) / len(changes)) if changes else 0.0


def plain_backtest(
    close: Sequence[float],
    signal: Sequence[float],
    fee: float,
    spread: float,
    slippage: float,
    bars_per_year: float,
) -> PlainResult:
    capital = [1.0]
    nets, positions, trades, charges = [], [], [], []
    ruined = False
    for t in range(1, len(close)):
        if ruined:
            nets.append(0.0)
            continue
        # During bar t the position is what the signal of bar t - 1 asked for.
        position = signal[t - 1]
        before = signal[t - 2] if t >= 2 else 0.0
        trade = abs(position - before)
        charge = trade * (fee + spread / 2 + slippage * usual_move(close, t - 1))
        net = position * (close[t] / close[t - 1] - 1) - charge
        if net <= -1:
            net, ruined = -1.0, True
        nets.append(net)
        positions.append(abs(position))
        trades.append(trade)
        charges.append(charge)
        capital.append(capital[-1] * (1 + net))

    n = len(nets)
    years = n / bars_per_year
    mean = math.fsum(nets) / n
    deviation = math.sqrt(math.fsum((x - mean) ** 2 for x in nets) / (n - 1)) if n > 1 else math.nan
    drawdown = max(1 - later / max(capital[: i + 1]) for i, later in enumerate(capital))
    growth = -math.inf if ruined else math.fsum(math.log(1 + x) for x in nets)
    return PlainResult(
        log_growth=growth,
        annual_return=math.exp(growth / years) - 1 if growth / years < 709 else math.inf,
        annual_volatility=deviation * math.sqrt(bars_per_year),
        sharpe=(
            mean / deviation * math.sqrt(bars_per_year)
            if deviation > 1e-9 * abs(mean)
            else math.nan
        ),
        max_drawdown=drawdown,
        annual_turnover=math.fsum(trades) / years,
        exposure=math.fsum(positions) / n,
        costs=math.fsum(charges),
        ruined=ruined,
    )
