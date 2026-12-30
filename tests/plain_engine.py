"""The engine once more, slow and plain, straight from the definitions.

It computes with 60 decimal digits, keeps whole curves, and uses other formulas than the fast
engine where there are any: capital instead of logarithms, the mean of the squares instead of
running deviations, all pairs of peak and trough instead of a running peak.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from itertools import pairwise

DIGITS = Context(prec=60, Emin=-(10**9), Emax=10**9)
ROUNDING = Decimal("1e-14")
RUIN = Decimal("1e-6")
ZERO = Decimal(0)


@dataclass
class PlainResult:
    log_growth: float
    annual_log_growth: float
    annual_volatility: float
    sharpe: float
    max_drawdown: float
    annual_turnover: float
    exposure: float
    costs: float
    ruined: bool


def plain_backtest(
    close: Sequence[float],
    signal: Sequence[float],
    fee: float,
    spread: float,
    slippage: float,
    bars_per_year: float,
) -> PlainResult:
    with localcontext(DIGITS):
        price = [Decimal(value) for value in close]
        wish = [Decimal(value) for value in signal]
        change = [ZERO] + [new / old - 1 for old, new in pairwise(price)]
        n = len(price) - 1
        capital = [Decimal(1)]
        net: list[Decimal] = []
        charges: list[Decimal] = []
        held: list[Decimal] = []
        traded: list[Decimal] = []
        for t in range(1, n + 1):
            if capital[-1] <= 0:
                net.append(ZERO)
                continue
            # During bar t the position is what the signal of bar t - 1 asked for.
            position, before = wish[t - 1], wish[t - 2] if t > 1 else ZERO
            seen = change[1:t][-20:]
            usual = (sum((c * c for c in seen), ZERO) / len(seen)).sqrt() if seen else ZERO
            price_of_trade = Decimal(fee) + Decimal(spread) / 2 + Decimal(slippage) * usual
            traded.append(abs(position - before))
            charges.append(traded[-1] * price_of_trade)
            held.append(abs(position))
            net.append(position * change[t] - charges[-1])
            if 1 + net[-1] <= RUIN:
                net[-1] = Decimal(-1)
            capital.append(capital[-1] * (1 + net[-1]))

        year = Decimal(bars_per_year)
        mean = sum(net, ZERO) / n
        spread_out = Decimal("NaN")
        if n > 1:
            spread_out = (
                ((sum((x * x for x in net), ZERO) / n - mean * mean) * n / (n - 1))
                .copy_abs()
                .sqrt()
            )
        varies = n > 1 and spread_out > ROUNDING * (1 + abs(mean))
        lowest = capital[-1]
        kept = Decimal(1)
        for value in reversed(capital):  # The lowest capital after each possible peak.
            lowest = min(lowest, value)
            kept = min(kept, lowest / value) if value > 0 else kept
        growth = capital[-1].ln() if capital[-1] > 0 else Decimal("-Infinity")
        return PlainResult(
            log_growth=float(growth),
            annual_log_growth=float(growth * year / n),
            annual_volatility=float(spread_out * year.sqrt()),
            sharpe=float(mean / spread_out * year.sqrt()) if varies else float("nan"),
            max_drawdown=float(1 - kept),
            annual_turnover=float(sum(traded, ZERO) * year / n),
            exposure=float(sum(held, ZERO) / n),
            costs=float(sum(charges, ZERO)),
            ruined=capital[-1] <= 0,
        )
