# Results

Every target of the plan with what was measured, misses included.

| Area | Target | Measured | |
|---|---|---|---|
| Wrong verdicts without any signal, 10 trials | at most 5 %, interval stated | **2.1 %** (2.0 to 2.3) | [reached](#how-often-the-verdict-is-wrong) |
| The same with 100 trials | at most 5 % | **1.4 %** (1.2 to 1.5) | reached |
| The same with 1,000 trials | at most 5 % | **0.7 %** (0.6 to 0.8) | reached |
| The reality check alone, 10 trials | not a target of the plan | 5.0 % (4.7 to 5.3) | **above 5 % is not excluded** |
| Real edges that are found | published for each strength and length, no target | 14.3 % for a Sharpe ratio of 1 and 93.9 % for 2, with 2,500 returns and 10 trials | [published](#how-often-a-real-edge-is-found) |
| Leaking strategies that the detector finds | 12 of 12 | **21 of 21** of its own, 60 of 62 of another author | [reached](#look-ahead-detector), with two known gaps |
| Clean strategies with an alarm | 0 of 12 | **0 of 20** of its own, 0 of 59 of another author | reached |
| 90 % intervals of the models | hold 88 to 92 %; published for each regime | not measured yet | open |
| 10,000 variants over 50,000 bars, 12 threads | at most 10 s | **3.4 s** (2.6 to 4.8) | [reached](#speed-of-the-engine) |
| Race of 1,000 strategies in the browser | 60 pictures per second on a mid-range laptop | not measured yet | open |
| First load of the lab | at most 250 KB compressed | not measured yet | open |

Then there is a study [on real returns](#well-known-rules-on-real-returns). It has no target. Its verdicts: not explained by luck alone for 1926 to 1989, consistent with luck for 1990 to 2026.

## Speed of the engine

| | Target | Measured | |
|---|---|---|---|
| 10,000 variants over 50,000 bars, 12 threads, without compiling | at most 10 s | **3.4 s** (2.6 to 4.8 s) | reached |

Median of five runs, with the fastest and the slowest in brackets. Measured on 30 December 2026 at commit `56d7547` with `just bench` at a priority below normal, on an AMD Ryzen 5 7600 (6 cores, 12 threads) with 32 GB, Windows 11, Python 3.13.18, NumPy 2.5.5 and Numba 0.68.1.

- **Compiling takes about 0.7 s** on the first call after a change of the code and is not part of the figures. Later starts load the compiled code from a file.
- The run contains costs with slippage, all metrics, the check of every signal, buy-and-hold, and the entry in the trial ledger. Before there was a ledger it took 0.89 s: the checksums of 4 GB of signals need more time than the engine.
- Since the engine copies every signal, so that a strategy cannot change it after the entry in the ledger, a run takes longer. In direct comparison it was 2.8 s instead of 2.1 s. The computer was in use, which is why the runs differ so much.
- Since then the ledger also keeps what each variant reached. That took no measurable time in a direct comparison with 2,000 variants.
- The signals lay ready in memory: 160 different rows of random positions, used again and again, because 10,000 rows would need 4 GB.
- With moving averages that are computed on the way, the same run takes 4.7 s (4.6 to 5.0 s). The signals of a strategy are computed with one Numba thread, which costs about half a second here.
- Before there was a ledger, a run took 4.0 s with one thread and 0.94 s with six. More than six threads bring nothing, as the processor has six cores.

Results are the same to the last bit with 1 and 12 threads; a test checks that.

## Look-ahead detector

| | Target | Measured | |
|---|---|---|---|
| Leaking strategies that are found | 12 of 12 | **21 of 21**, in each of 100 synthetic markets | reached |
| Clean strategies with an alarm | 0 of 12 | **0 of 20**, in each of 100 synthetic markets | reached |
| Blind test at commit `45d02de`: ordinary leaks found | none | **42 of 46 = 91.3 %** (79.2 to 97.6 %) | |
| Blind test at commit `45d02de`: false alarms | none | **2 of 37 = 5.4 %** (0.7 to 18.2 %) | |
| Second blind test at commit `7e9a505`: ordinary leaks found | none | **60 of 62 = 96.8 %** (88.8 to 99.6 %) | |
| Second blind test at commit `7e9a505`: hidden leaks found | none | **10 of 10 = 100 %** (69.2 to 100 %) | |
| Second blind test at commit `7e9a505`: false alarms | none | **0 of 59 = 0 %** (0 to 6.1 %) | |

Repeat it with `uv run python -m studies.leaks`. The strategies of the first two lines were written together with the detector, so they are no estimate for strategies of others. The first blind test was made before the changes that it led to. The second one used 133 new strategies of another author, and the detector was not changed after it. In both, one author chose the mix, so it is no sample of real strategies; the intervals are 95 % and exact. The two leaks that the second one missed show gaps that are still open: no built-in market has a jump that comes back, and none has holidays. See [how it is checked](methods/leakage.md#how-it-is-checked).

## How often the verdict is wrong

In worlds with nothing but luck, "not explained by luck alone" is wrong. The target is at most 5 % of the runs. It counts as reached if the upper end of the 95 % interval is at most 5 %.

| Trials | Runs | Verdict wrong | Deflated Sharpe ratio alone | Reality check alone | If nobody counts the trials | |
|---|---|---|---|---|---|---|
| 10 | 24,000 | **2.1 %** (2.0 to 2.3) | 2.7 % (2.5 to 2.9) | 5.0 % (4.7 to 5.3) | 25.0 % (24.4 to 25.5) | reached |
| 100 | 24,000 | **1.4 %** (1.2 to 1.5) | 1.6 % (1.4 to 1.7) | 4.6 % (4.3 to 4.9) | 62.6 % (62.0 to 63.2) | reached |
| 1,000 | 24,000 | **0.7 %** (0.6 to 0.8) | 0.7 % (0.6 to 0.8) | 3.9 % (3.7 to 4.2) | 68.6 % (68.0 to 69.2) | reached |

- Half of the runs have unrelated variants (coins), half have related ones (crossings of moving averages with neighbouring settings). There are four kinds of weather and lengths of 500, 1,250 and 2,500 returns, which makes 72 cells of 1,000 runs.
- The intervals (Clopper-Pearson) are for the mean rate of these cells. The cells differ, but that only makes them wider than necessary (Hoeffding 1956). They say nothing about other rules or other markets.
- No single cell is above 5 % in a binomial test at 0.05/72. The highest ones are 5.1 % for the verdict, 6.5 % for the deflated ratio and 7.0 % for the reality check; among 72 cells some lie above 5 % by chance.
- **The reality check alone does not reach the target with 10 trials.** It is at its level and not below it: the interval ends at 5.3 %. For related variants it is wrong in 5.1 % (4.9 to 5.3) of the runs.
- The verdict stays far below 5 % because the deflated Sharpe ratio is strict, above all for unrelated variants: there the verdict was wrong in 9 of 36,000 runs, for related ones in 2.8 % (2.6 to 2.9). The [reason](methods/statistics.md#what-the-best-of-many-shows-by-luck) lies in its formula. This is not free, as the next table shows.

### How often a real edge is found

One of the variants is exactly the planted signal, a momentum rule of 20 bars. The others have different lookbacks. The Sharpe ratio is annual and before costs, a year has 252 bars, and each value comes from 1,600 runs, with an interval of at most 2.5 points to each side. There are no other trials in the study.

Verdict "not explained by luck alone", with the reality check alone in brackets:

| True Sharpe ratio | Trials | 500 returns | 1,250 | 2,500 | 5,000 |
|---|---|---|---|---|---|
| 0.5 | 10 | 1.4 % (7.4 %) | 1.2 % (7.2 %) | 0.8 % (10.6 %) | 0.7 % (14.2 %) |
| 0.5 | 100 | 1.4 % (6.3 %) | 1.1 % (8.1 %) | 0.6 % (8.6 %) | 0.2 % (12.6 %) |
| 1.0 | 10 | 5.2 % (16.6 %) | 8.6 % (31.2 %) | 14.3 % (53.6 %) | 26.4 % (83.7 %) |
| 1.0 | 100 | 2.9 % (16.2 %) | 6.1 % (31.4 %) | 9.2 % (48.1 %) | 17.0 % (76.4 %) |
| 1.5 | 10 | 13.0 % (36.1 %) | 31.3 % (67.8 %) | 61.4 % (93.3 %) | 89.9 % (99.9 %) |
| 1.5 | 100 | 10.4 % (34.9 %) | 23.9 % (64.4 %) | 46.3 % (90.6 %) | 78.3 % (99.4 %) |
| 2.0 | 10 | 30.4 % (61.9 %) | 68.9 % (92.9 %) | 93.9 % (99.5 %) | 99.9 % (100.0 %) |
| 2.0 | 100 | 23.3 % (55.9 %) | 55.9 % (90.4 %) | 86.9 % (99.7 %) | 99.3 % (100.0 %) |
| 3.0 | 10 | 73.6 % (92.8 %) | 98.7 % (99.9 %) | 100.0 % (100.0 %) | 100.0 % (100.0 %) |
| 3.0 | 100 | 60.9 % (90.8 %) | 94.9 % (99.9 %) | 99.9 % (100.0 %) | 100.0 % (100.0 %) |

- **Weak edges are missed.** With a true ratio of 1 and ten years of daily returns, the verdict speaks against luck in 14.3 % of the cases with 10 trials and in 9.2 % with 100. "Consistent with luck" does not mean that there is nothing.
- With a true ratio of 0.5, the verdict is hardly ever against luck, and more bars do not help. Costs are the reason: in 60 worlds of 5,000 bars with 10 trials, they left about 0.28 of the 0.5. They also cost the fast rules much more than the slow ones, which spreads the trials apart. The deflated ratio takes this spread for luck and asks for about 0.4, which is more than the edge itself.
- The reality check alone finds much more. The rule with both was fixed before the studies and is kept; the verdict shows the value of each method, so that the difference can be seen.
- These rates belong to this family of rules. With other rules, other signals or higher costs they are different.
- The methods disagreed in 16.8 % of all runs of the study.

### Returns that depend on each other

These returns are worth nothing, but each depends on the ones before. "Memory 0.9" means that each return keeps 90 % of the one before; "signs 50" means that the direction is thrown anew every 50 bars. Half of the variance is common to all trials. Each value is the rate of wrong answers in 1,000 runs with 1, 10 and 100 trials. (!) marks the ones that are too high in a binomial test at 0.05/63.

| Kind | Returns | Verdict, 1 trial | 10 | 100 | Deflated, 1 | 10 | 100 | Reality check, 1 | 10 | 100 |
|---|---|---|---|---|---|---|---|---|---|---|
| memory 0.3 | 500 | 4.8 % | 4.4 % | 1.7 % | 4.8 % | 5.0 % | 2.2 % | 5.2 % | 6.2 % | 3.2 % |
| memory 0.3 | 1,250 | 5.5 % | 5.2 % | 2.8 % | 5.8 % | 5.8 % | 2.8 % | 5.8 % | 7.9 % (!) | 5.2 % |
| memory 0.3 | 2,500 | 3.8 % | 3.1 % | 2.2 % | 4.2 % | 3.4 % | 2.3 % | 3.9 % | 4.8 % | 4.2 % |
| memory 0.6 | 500 | 5.3 % | 3.7 % | 2.1 % | 5.7 % | 4.9 % | 4.0 % | 6.2 % | 4.9 % | 3.5 % |
| memory 0.6 | 1,250 | 4.2 % | 3.2 % | 2.7 % | 4.8 % | 4.4 % | 3.2 % | 4.4 % | 4.3 % | 3.6 % |
| memory 0.6 | 2,500 | 5.2 % | 3.5 % | 2.4 % | 5.3 % | 4.1 % | 2.7 % | 5.6 % | 5.1 % | 4.8 % |
| memory 0.9 | 500 | 3.5 % | 2.2 % | 0.3 % | 5.1 % | 5.4 % | 5.8 % | 4.8 % | 2.6 % | 0.4 % |
| memory 0.9 | 1,250 | 4.9 % | 2.6 % | 2.4 % | 5.6 % | 4.4 % | 4.2 % | 5.5 % | 3.8 % | 2.7 % |
| memory 0.9 | 2,500 | 3.3 % | 2.4 % | 1.2 % | 4.3 % | 3.8 % | 2.3 % | 3.7 % | 3.6 % | 1.6 % |
| memory 0.97 | 500 | 8.7 % (!) | 6.6 % | 1.5 % | 9.9 % (!) | 10.7 % (!) | 12.6 % (!) | 9.9 % (!) | 8.8 % (!) | 1.8 % |
| memory 0.97 | 1,250 | 5.4 % | 3.0 % | 0.3 % | 6.6 % | 5.8 % | 7.8 % (!) | 6.0 % | 3.4 % | 0.3 % |
| memory 0.97 | 2,500 | 4.8 % | 1.6 % | 1.1 % | 5.4 % | 5.0 % | 4.7 % | 6.2 % | 2.2 % | 1.3 % |
| signs 20 | 500 | 4.1 % | 1.8 % | 0.7 % | 4.9 % | 3.5 % | 3.5 % | 5.0 % | 2.7 % | 1.5 % |
| signs 20 | 1,250 | 3.0 % | 3.0 % | 2.3 % | 3.7 % | 4.2 % | 3.9 % | 3.4 % | 4.1 % | 3.4 % |
| signs 20 | 2,500 | 3.4 % | 3.2 % | 2.3 % | 4.4 % | 4.1 % | 3.5 % | 4.0 % | 4.6 % | 3.4 % |
| signs 50 | 500 | 0.8 % | 3.9 % | 0.6 % | 1.9 % | 7.5 % (!) | 5.4 % | 1.4 % | 5.3 % | 0.6 % |
| signs 50 | 1,250 | 3.3 % | 2.1 % | 0.2 % | 4.2 % | 3.9 % | 3.3 % | 4.2 % | 2.8 % | 0.2 % |
| signs 50 | 2,500 | 4.1 % | 2.9 % | 1.0 % | 4.6 % | 5.1 % | 3.8 % | 5.6 % | 3.7 % | 1.4 % |
| signs 100 | 500 | 1.9 % | 2.2 % | 1.6 % | 2.1 % | 5.6 % | 1.6 % | 1.9 % | 6.3 % | 1.6 % |
| signs 100 | 1,250 | 1.7 % | 2.6 % | 0.5 % | 2.1 % | 6.7 % | 7.9 % (!) | 3.2 % | 3.9 % | 0.5 % |
| signs 100 | 2,500 | 2.9 % | 2.1 % | 0.2 % | 4.1 % | 4.1 % | 4.0 % | 4.3 % | 3.2 % | 0.2 % |

- **The limit:** with 500 returns and a memory of 0.97, the verdict on a single trial is wrong in 8.7 % of the runs. About 65 such returns say as much as one independent one, so 500 of them are worth about 8. From 1,250 returns on no cell is too high for the verdict.
- Each method alone reaches less far than both together, as the marks show. The highest rate of the deflated ratio is 12.6 %, the one of the reality check 9.9 %.

### The whole way of a user

Here everything runs as with `fluke run`: 50 coins were tried before in the same market and 50 in another one, all in the same ledger. Then come the check for look-ahead, the costs and the verdict on 1,250 returns, and a final period of 250 new ones.

| True Sharpe ratio | Trials of the family | Runs | Reality check alone | Verdict from the search | With the final period |
|---|---|---|---|---|---|
| none | 10 | 1,600 | 0.2 % (0.1 to 0.6) | 0.0 % (0.0 to 0.2) | 0.0 % (0.0 to 0.2) |
| none | 100 | 1,600 | 0.9 % (0.5 to 1.5) | 0.1 % (0.0 to 0.5) | 0.0 % (0.0 to 0.2) |
| 2.0 | 10 | 800 | 71.6 % (68.4 to 74.7) | 4.0 % (2.8 to 5.6) | 1.9 % (1.1 to 3.1) |
| 2.0 | 100 | 800 | 75.9 % (72.8 to 78.8) | 31.9 % (28.7 to 35.2) | 16.0 % (13.5 to 18.7) |
| 3.0 | 10 | 800 | 97.8 % (96.5 to 98.7) | 37.4 % (34.0 to 40.8) | 31.1 % (27.9 to 34.5) |
| 3.0 | 100 | 800 | 99.1 % (98.2 to 99.6) | 83.2 % (80.5 to 85.8) | 64.8 % (61.3 to 68.1) |

- Without an edge, the verdict was wrong in 2 of 3,200 runs before the final period and in none after it.
- **Earlier trials cost a lot.** With a true ratio of 2 and 10 trials, the verdict finds 4.0 % instead of 68.9 % without them. Ten different lookbacks differ much in their results, the deflated ratio takes that for the spread of luck, and with about a hundred trials more it asks for the best of all of them at this spread. With 100 neighbouring lookbacks the spread is smaller, and more is found. The reality check loses little.
- 250 new bars are few. They miss about half of the edges with a ratio of 2 that the search had found.

### How it was made

The [design](../studies/error_rates_2.toml) with its seeds and the rule for the target was committed before the main run at commit `4e5b650`, and nothing was changed after it. It also names the seeds that were used until then. Repeat it with `uv run python -m studies.error_rates`; it took 261 minutes with 7 processes below normal priority, on the computer named above, which was busy with other work all the time. All 327 cells are in [error_rates_2.json](../studies/error_rates_2.json). A small version runs with the tests.

**The first study** of 30 December 2026 (design at commit `9715fe9`) is replaced. It found wrong verdicts in 2.1 %, 1.5 % and 0.8 % of the runs with 10, 100 and 1,000 trials, and with a true ratio of 2 over 2,500 returns it found 95.6 % and 88.6 % of the edges with 10 and 100 trials. A review showed that both tests were too sure of returns that depend on each other, and that trials could be hidden or watered down. The first study contained neither case. Both tests were changed, so its rates no longer describe the verdict.

## Well-known rules on real returns

Somebody tries 72 well-known rules in each of ten US industry portfolios and takes the best result after costs. That makes 720 trials. What is the verdict, and what do the same steps give if the order of the days is an accident?

| | 1926 to 1989 | 1990 to October 2026 |
|---|---|---|
| Search, then final period | to 1969, then 20 years | to 2014, then almost 12 years |
| Winner | mean of 1 day against 20 days, consumer nondurables | mean of 100 days against 250 days, utilities |
| Sharpe ratio before costs | 1.49 | 0.71 |
| after costs, with 90 % interval | 1.16 (0.92 to 1.39) | 0.71 (0.37 to 1.04) |
| What the best of 720 shows by luck, by the deflated ratio | 0.60 | 0.86 |
| Reality check | p = 0.005, the lowest value possible here | p = 0.015 |
| Deflated Sharpe ratio | p = 0.0001 | p = 0.78 |
| Final period | 1.30 (0.79 to 1.80), p = 0.00004 | 0.22 (-0.26 to 0.70), p = 0.23 |
| Holding the same portfolio, search and final period | 0.67 and 1.07 | 0.66 and 0.55 |
| **Verdict** | **not explained by luck alone** | **consistent with luck** |

All ratios are annual. Two periods have two verdicts, so the chance that at least one is wrong is up to twice 5 %.

### Beside worlds of luck

In 500 worlds the days are in a random order, the same one for all ten portfolios. In 500 others, blocks of 20 days are drawn, so patterns shorter than about a month survive. The columns show the middle of the worlds with their 5 % and 95 % points, and p, how often a world reaches at least the real value. The smallest possible p is 0.002.

| Best Sharpe ratio after costs | Real | Random order | p | Blocks of 20 days | p |
|---|---|---|---|---|---|
| **1926 to 1989**, all rules | 1.16 | 0.43 (0.30 to 0.59) | 0.002 | 0.96 (0.74 to 1.19) | 0.090 |
| momentum | 1.05 | 0.30 (0.16 to 0.46) | 0.002 | 0.85 (0.65 to 1.11) | 0.094 |
| breakouts | 1.02 | 0.41 (0.28 to 0.57) | 0.002 | 0.92 (0.71 to 1.15) | 0.216 |
| crossings of means | 1.16 | 0.39 (0.26 to 0.55) | 0.002 | 0.91 (0.68 to 1.16) | 0.056 |
| band reversal | -0.15 | 0.10 (-0.05 to 0.29) | 1.000 | 0.02 (-0.19 to 0.25) | 0.908 |
| the winner in the final period | 1.30 | 0.37 (-0.12 to 0.89) | 0.002 | 1.20 (0.61 to 1.82) | 0.375 |
| **1990 to 2026**, all rules | 0.71 | 0.58 (0.42 to 0.78) | 0.140 | 0.66 (0.45 to 0.99) | 0.417 |
| momentum | 0.56 | 0.45 (0.27 to 0.65) | 0.194 | 0.51 (0.22 to 0.87) | 0.395 |
| breakouts | 0.68 | 0.55 (0.39 to 0.74) | 0.126 | 0.61 (0.35 to 0.98) | 0.377 |
| crossings of means | 0.71 | 0.55 (0.37 to 0.76) | 0.102 | 0.61 (0.37 to 0.94) | 0.329 |
| band reversal | 0.28 | 0.23 (0.03 to 0.42) | 0.355 | 0.39 (0.18 to 0.64) | 0.806 |
| the winner in the final period | 0.22 | 0.09 (-0.38 to 0.57) | 0.357 | 0.15 (-0.43 to 0.76) | 0.435 |

How often the same steps speak against luck in these worlds, with 95 % intervals:

| Worlds | Reality check alone | Verdict from the search | With the final period |
|---|---|---|---|
| 1926 to 1989, random order | 5.8 % (3.9 to 8.2) | 0.0 % (0.0 to 0.7) | 0.0 % (0.0 to 0.7) |
| 1926 to 1989, blocks | 99.2 % (98.0 to 99.8) | 46.6 % (42.2 to 51.1) | 46.0 % (41.6 to 50.5) |
| 1990 to 2026, random order | 4.8 % (3.1 to 7.1) | 0.0 % (0.0 to 0.7) | 0.0 % (0.0 to 0.7) |
| 1990 to 2026, blocks | 27.8 % (23.9 to 32.0) | 0.0 % (0.0 to 0.7) | 0.0 % (0.0 to 0.7) |

Every family also got a verdict in every portfolio from the search alone. In the early period 12 of 40 are against luck: 2 of momentum, 5 of breakouts, 5 of crossings and none of band reversal. In the late period none is.

### What this means and what it does not

- **In the early returns the order of the days matters.** No random order comes near the real result. This says something about the prices, and it does not say that anybody could have earned it.
- **Most of it is a pattern of less than a month.** Worlds made of blocks of 20 days keep it: their middle result is 0.96, the real one is 1.16; in the final period it is 1.20 and 1.30. One known reason is that many stocks were not traded each day, so that the index follows its own past while nobody could trade at its prices. The study cannot tell this from anything else.
- **The costs are too low for that time.** Both periods pay 0.05 % fee and 0.05 % spread, and slippage of 5 % of a usual daily move. Trading was much more expensive before 1990. The fast rules would suffer most: at the assumed costs, momentum of 5 days in the same portfolio already falls from 1.68 to 1.05.
- **In the late returns nothing is left to explain.** One random order in seven gives a better result than the real one, and in the final period the winner has a lower ratio than the portfolio itself. The two tests disagree here: the reality check alone says p = 0.015.
- "Consistent with luck" is weak evidence. The deflated ratio asked for 0.86 because the families differ much in what they earn, so an edge of 0.7 could not have been found among so many trials.
- **These data are not untouched.** Such rules were published for US stocks in 1992, and others have searched the same returns for decades. Their trials are in no ledger here, so the early verdict cannot mean that the rules were found without luck. The final period of the early part was already known to those authors.
- Interest on cash, the cost of borrowing for short positions and taxes are left out. The ten portfolios resemble each other, and the tests treat each as one more chance, which is strict.
- Two expectations of the design did not come true. It called "consistent with luck" the likely answer whatever the data are, and it expected that a rule can pass because the market rises. The rise alone did not lead to a single wrong verdict in 1,000 worlds, though it lifts the best result to about 0.4 to 0.6.
- Nothing here says anything about future returns.

### How it was made

The returns are the ten value-weighted daily industry portfolios of the [Kenneth R. French data library](data.md), as downloaded on 30 December 2026. They are not part of the repository, and neither is the ledger. The [design](../studies/industries.toml) with the rules, the periods, the costs and the seeds was committed at `30cd625`, before any result on these returns had been seen, and nothing was changed after it. The program was written with made-up markets. The run took 153 minutes with 6 processes below normal priority. All published figures are in [industries.json](../studies/industries.json).

Repeat it with `uv run fluke data french --industries 10 --accept-terms` and `uv run fluke study industries`. It refuses a file that has changed since, and it refuses to open the final period a second time on the same computer.
