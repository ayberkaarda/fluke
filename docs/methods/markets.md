# Markets

A market is a series of bars with its origin, what is odd about it, and, if it was made by Fluke, the true answer. A strategy gets the bars only.

`time` is the moment in UTC at which a bar opens. A signal is computed at its close. Values that a source does not give are NaN, never a guess.

## Synthetic markets

The simple return from bar *t* to *t + 1* is

> *r*(*t* + 1) = *k* · *s*(*t*) + *σ*(*t* + 1) · *z*(*t* + 1)

- *z* has mean 0, variance 1 and no memory.
- *σ* is the volatility of the bar. Its mean square is the variance that was asked for.
- *s*(*t*) is the planted signal, +1 or −1, known at the close of bar *t*.
- *k* is its strength. Without a signal it is 0, and then no rule can expect to earn anything.

| World | *σ* and *z* |
|---|---|
| `random-walk` | *σ* constant, *z* normal |
| `clusters` | GARCH(1,1) after [Bollerslev (1986)](https://doi.org/10.1016/0304-4076(86)90063-1), with 0.08 for the last shock and 0.90 for the last variance |
| `heavy-tails` | *σ* constant, *z* from Student's t distribution with 4 degrees of freedom, scaled to variance 1 |
| `regimes` | calm and stormy periods, 200 and 50 bars long on average; storms have three times the volatility |

| Signal | *s*(*t*) | Can a rule find it in the prices? |
|---|---|---|
| `momentum` | the sign of the move over the last bars | yes |
| `reversal` | the opposite | yes |
| `hidden` | a coin that is thrown again after a number of bars | no, only the stored signal knows it |

**The true answer.** Whoever holds *s*(*t*) during the next bar earns *k* on average, with a standard deviation of *σ*. Because *z* does not depend on the past, this holds in all four worlds. The strength is set to *k* = *σ* · *S* / √(bars per year), so *S* is the annual Sharpe ratio before costs. It is an expectation; a single market of ten years misses it by about 0.3.

The seed, all settings, the Sharpe ratio and the signal are stored with the market. The noise has a random stream of its own: with the same seed, a market with and one without a signal have the same noise.

Known weaknesses:

- There is no drift. Real markets have risen over long periods, so a rule that is mostly long has an advantage there that has nothing to do with timing.
- Regimes change the volatility only. If they changed the mean return, a world "without a signal" would have one.
- Shocks are cut at ±50 %. This keeps the mean at zero and makes the variance slightly smaller than stated, by an amount that does not matter at the usual volatility of 1 %.
- Open, high, low and volume look plausible and carry no information.

## Null worlds

A null world has the returns of a given market in another order, so there is nothing left to predict.

| Method | Keeps | Destroys |
|---|---|---|
| Permutation | every single return | every dependence in time, clusters of volatility included |
| Block bootstrap, blocks of fixed length on a circle ([Politis and Romano, 1992](https://www.stat.purdue.edu/docs/research/tech-reports/1991/tr91-03.pdf)) | what happens within a block | dependence longer than a block |

Both keep the mean return. A rule that is mostly long still earns it, so compare with buy-and-hold. A signal that is shorter than a block survives in part. A null world of a real market still consists of real returns and must not be passed on either.

## Files

| Source | Command | Checks |
|---|---|---|
| Kenneth R. French data library, daily value-weighted returns of US industries | `fluke data french` | one host, no redirects, at most 20 MB, exactly one file in the archive, unpacked in memory with a limit, every line against the format |
| CSV file of the user | `fluke data csv FILE` | at most 200 MB and 2,000,000 rows, UTF-8, every problem with the number of its line |

The library gives returns in percent with two decimals. They become an index that starts near 100; the first return only sets its level. If returns are missing, the series starts after the last missing one, and this is listed.

A CSV file needs a header with `time` or `date` and `close`. `open`, `high`, `low` and `volume` are used if they are there, other columns are ignored. Times are ISO 8601 or seconds, milliseconds or microseconds since 1970; without a time zone they count as UTC. Numbers have a decimal point. Commas or semicolons separate the columns.

Nothing is filled. What is odd but usable is listed:

| Finding | Meaning |
|---|---|
| `missing-bars` | the next bar comes later than the usual step, or more than four days later in prices of workdays |
| `price-jump` | a move of more than 20 times the median move |
| `duplicate` | a repeated line, left out |
| `missing-value` | returns that the source marks as missing |
| `reversed` | the newest bar came first, and the order was turned round |

Two different prices for the same time, a wrong order, and prices that cannot be are errors.

The findings use the whole series. They are for the reader, and no strategy sees them.

Prices are kept as Parquet files in the data folder of the user. Fluke refuses to write prices of real markets into a Git repository.
