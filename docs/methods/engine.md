# Engine

`backtest(market, strategy, costs)` is the only way in. It takes signals and never positions.

## From signals to results

At the close of bar *t* a strategy gives a signal *p*(*t*) from −1 (short) to 1 (long). It is held until the next close:

> net(*t* + 1) = *p*(*t*) · *r*(*t* + 1) − |*p*(*t*) − *p*(*t* − 1)| · cost(*t*)

with *r*(*t* + 1) = close(*t* + 1) / close(*t*) − 1 and *p*(−1) = 0. The signal of the last bar has no next bar and does not count. The capital is multiplied by 1 + net.

There is no option for the shift ([ADR 0001](../adr/0001-position-on-the-next-bar.md)). A strategy gets the bars in memory that cannot be made writable, and it does not get the true answer of a synthetic market.

**The engine guards the shift and the [trial ledger](ledger.md), and nothing else.** A strategy sees the whole series. If it computes the signal of a bar from the next close, the engine pays out the gain and notices nothing. Every result therefore has a field `audit`:

| `audit` | Meaning |
|---|---|
| `unchecked` | nobody has looked for look-ahead |
| `uncheckable` | the signals came as an array without their rule (`UnauditedSignals`, for tests and known answers), so nobody can look |

The [look-ahead detector](leakage.md) is a separate step. A [verdict](verdict.md) needs its report, tied to the result by checksums, and refuses everything else.

Signals that are not numbers from −1 to 1 are an error that names the variant and the bar.

## Costs

> cost(*t*) = fee + spread / 2 + slippage · volatility(*t*)

`volatility(t)` is the root mean square of the last 20 returns up to the close of bar *t*. The first bar has no return yet, so its slippage is 0. All three parts have to be stated. `CostModel.none()` stands for no costs, and a result from it says so (`costs.is_free`).

## Metrics

| Metric | Definition |
|---|---|
| Total return | final capital / first capital − 1 |
| Annual return | the constant yearly return with the same final capital. The engine stores its logarithm, because the return of a short, steep series can exceed all numbers; it is then shown as infinite |
| Annual volatility | standard deviation of net (divisor *n* − 1) · √(bars per year) |
| Sharpe ratio | mean of net / standard deviation of net · √(bars per year); undefined if net varies less than 1e-14, which is the rounding of the prices |
| Largest drawdown | largest loss from a peak of the capital, divided by the peak |
| Annual turnover | sum of all changes of position per year |
| Exposure | mean of \|*p*\| |
| Costs | sum of all costs, each as a fraction of the capital of its time |

The interest rate for the Sharpe ratio is 0. Buy-and-hold is measured by the same engine with the same costs.

If a bar leaves at most a millionth of the capital, all of it counts as lost: the result is −100 %, and nothing happens after that. Without this limit the last digit of a return could decide between nothing and next to nothing. A price that falls as far as prices may fall within a bar, to a thousandth, is no ruin.

## How it is checked

- A second engine in plain Python gives the same values. It computes with 60 decimal digits and uses other formulas where there are any: capital instead of logarithms, the mean square instead of running deviations, all pairs of peak and trough instead of a running peak. It shares the definitions above, so a wrong definition would not show. The relative difference is at most 1e-8 on random short markets with extreme moves, 1e-9 on markets with 1,500 bars.
- A small case is computed on paper with fractions.
- Properties on random markets: more costs never increase the final capital, no position gives no result, and other prices in the future change no past signal and no past cost.
- 1 and 12 threads give the same bits, and so does another number of variants in memory. Every variant is computed by one thread. The signals of a strategy are computed while Numba is limited to one thread, because the rounding of a sum over several threads depends on their number. Threads that a strategy starts by other means are outside of this promise.
- `just bounds` runs all tests with bounds checks in the compiled code. The loops then use one thread, because Numba loses errors from inside a parallel loop.
- By hand: with the shift of one bar removed, or with a slippage that sees the next bar, tests fail.

## Known weaknesses

- A position is a constant fraction of the capital. Keeping it constant while prices move needs small trades, and these are not charged. This concerns short and partial positions; a full long position needs no such trades.
- The position at the end stays open, so its closing costs are missing.
- Costs do not depend on the size of the trade in money. Interest, dividends and the price of borrowing for short positions are not included.
- A trade gets the closing price. In reality the signal needs this price before one can trade at it.
