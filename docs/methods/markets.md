# Markets

A market is a series of bars with its origin, what is odd about it, and, if it was made by Fluke, the true answer. A strategy gets the bars only.

`time` is the moment in UTC at which a bar opens. A signal is computed at its close. Values that a source does not give are NaN, never a guess.

## Synthetic markets

The simple return from bar *t* to *t + 1* is

> *r*(*t* + 1) = *k* · *s*(*t*) + *σ*(*t* + 1) · *z*(*t* + 1)

- *z* has mean 0 and variance 1, whatever happened before.
- *σ* is the volatility of the bar. Its mean square is the variance that was asked for.
- *s*(*t*) is the planted signal, +1 or −1, known at the close of bar *t*.
- *k* is its strength. Without a signal it is 0, and then no rule can expect to earn anything before costs.

| World | *σ* and *z* |
|---|---|
| `random-walk` | *σ* constant, *z* normal |
| `clusters` | GARCH(1,1) after [Bollerslev (1986)](https://doi.org/10.1016/0304-4076(86)90063-1), with 0.08 for the last shock and 0.90 for the last variance |
| `heavy-tails` | *σ* constant, *z* from Student's t distribution with 4 degrees of freedom, cut at ±15 and then scaled to variance 1 |
| `regimes` | calm and stormy periods, 200 and 50 bars long on average; storms have three times the volatility; the first state is drawn with the long-run shares |

| Signal | *s*(*t*) | Can a rule find it in the prices? |
|---|---|---|
| `momentum` | the sign of the move over the last bars | yes |
| `reversal` | the opposite | yes |
| `periods` | a coin that counts for a number of bars | weakly: the first returns of a period lean to its side |
| `hidden` | a coin that is thrown for every bar | no, only the stored signal knows it |

**The true answer.** Whoever holds *s*(*t*) during the next bar earns *k* on average. Because the mean of *z* does not depend on the past, this holds in all four worlds, and the variance of the gain is the mean square of *σ*. The strength is set to *k* = *σ* · *S* / √(bars per year), so *S* is the annual Sharpe ratio before costs. It is a property of the world and not of one market: a single market of ten years misses it by about 0.3.

This is the ratio of the follower who always holds a full position. Who also knows *σ* can do better in worlds with storms by holding less in them.

**The limits.** Prices must stay positive, so a shock is cut at ±75 %, and *z* at ±15. The settings are limited so that this does not disturb the stated numbers: a volatility of at most 2 % per bar with clusters and 10 % in a storm, and a GARCH process with a finite fourth moment. `tests/test_truth.py` checks 15 worlds, up to the edges of these limits, over at least 200 seeds each: volatility, also of the first bar; the Sharpe ratio of the follower; and that three simple rules on past returns earn nothing without a signal and with a hidden one. With 4,000 markets for each world, the mean square of the returns was within 1 % of the stated one, or within two standard errors where few changes of regime made the estimate itself coarser.

The seed, all settings, the Sharpe ratio and the signal are stored with the market. The noise has a random stream of its own: with the same seed, a market with and one without a signal have the same noise.

Known weaknesses:

- There is no drift. Real markets have risen over long periods, so a rule that is mostly long has an advantage there that has nothing to do with timing.
- Regimes change the volatility only. If they changed the mean return, a world "without a signal" would have one.
- A GARCH market starts at its mean volatility and has 500 bars to move away from it. With a very long memory, the first bars are calmer or wilder less often than later ones.
- Open, high, low and volume look plausible and carry no information.

## Null worlds

A null world has the returns of a given market in another order.

| Method | Keeps | Destroys |
|---|---|---|
| Permutation | every single return, each exactly once, so also their mean | on average over all orders, every dependence in time, clusters of volatility included. One trace remains: a return that was used up cannot come again, so after a high one the mean of the rest is lower by a share of 1 / (*n* − 1) |
| Block bootstrap, blocks of fixed length on a circle (Politis and Romano, "A circular block-resampling procedure for stationary data", 1992) | what happens within a block; mean and distribution on average only, as some returns come several times and others never | dependence across the borders of blocks |

These are statements about many null worlds. A single one can have a pattern by accident, and showing what accident can do is its purpose. Its true answer is therefore stored as unknown, and not as a Sharpe ratio of 0.

At least 100 returns are needed, and at least 10 blocks must fit into the series. A pattern within blocks survives almost completely: 100 returns that alternate keep nine tenths of the pattern with blocks of 10.

A rule that is mostly long still earns the mean return, so compare with buy-and-hold. A null world of a real market still consists of real returns and must not be passed on either.

## Files

| Source | Command | Checks |
|---|---|---|
| Kenneth R. French data library, daily value-weighted returns of US industries | `fluke data french` | one host, no redirects, no compressed answers, at most 20 MB, exactly one file in the archive, stored or deflated, unpacked in memory with a limit, every line against the format |
| CSV file of the user | `fluke data csv FILE` | at most 200 MB and 2,000,000 rows, UTF-8, every problem with the number of its line |

The library gives returns in percent with two decimals. They become an index that starts near 100; the first return only sets its level. If returns are missing, the series starts after the last missing one, and this is listed.

A CSV file needs a header with `time` or `date` and `close`. `open`, `high`, `low` and `volume` are used if they are there, other columns are ignored. Times are ISO 8601 or seconds, milliseconds or microseconds since 1970; without a time zone they count as UTC. Numbers have a decimal point. Commas or semicolons separate the columns.

Nothing is filled. What is odd but usable is listed:

| Finding | Meaning |
|---|---|
| `missing-bars` | the next bar comes later than the usual step, or more than four days later in prices of workdays |
| `missing-days` | weekdays without a bar in prices of workdays; most are holidays, and the command line only counts them |
| `price-jump` | a move of more than 20 times the median move |
| `duplicate` | a repeated line, left out |
| `missing-value` | returns that the source marks as missing |
| `reversed` | the newest bar came first, and the order was turned round |

Two different prices for the same time, a wrong order, and prices that cannot be are errors. A price lies between 1e-100 and 1e100, and a close is at most 1,000 times the one before, or a thousandth of it. Within these limits no return is rounded to a total loss and nothing in the engine overflows.

The findings use the whole series. They are for the reader, and no strategy sees them.

Prices are kept as Parquet files in the data folder of the user. Fluke refuses to write prices of real markets into a Git repository, also through a link. The name of a synthetic market contains a checksum of its settings, so that different worlds never replace each other.
