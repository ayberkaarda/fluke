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

Then there is a study [on real returns](#well-known-rules-on-real-returns). It has no target.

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
