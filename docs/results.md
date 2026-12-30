# Results

Measured values next to the targets of the plan. So far there are four.

## Speed of the engine

| | Target | Measured | |
|---|---|---|---|
| 10,000 variants over 50,000 bars, 12 threads, without compiling | at most 10 s | **3.4 s** (2.6 to 4.8 s) | reached |

Median of five runs, with the fastest and the slowest in brackets. Measured on 30 December 2026 at commit `56d7547` with `just bench` at a priority below normal, on an AMD Ryzen 5 7600 (6 cores, 12 threads) with 32 GB, Windows 11, Python 3.13.18, NumPy 2.5.5 and Numba 0.68.1.

- **Compiling takes about 0.7 s** on the first call after a change of the code and is not part of the figures. Later starts load the compiled code from a file.
- The run contains costs with slippage, all metrics, the check of every signal, buy-and-hold, and the entry in the trial ledger. Before there was a ledger it took 0.89 s: the checksums of 4 GB of signals need more time than the engine.
- Since the engine copies every signal, so that a strategy cannot change it after the entry in the ledger, a run takes longer. In direct comparison it was 2.8 s instead of 2.1 s. The computer was in use, which is why the runs differ so much.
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

Repeat it with `uv run python -m studies.leaks`. The strategies of the first two lines were written together with the detector, so they are no estimate for strategies of others. The blind test was made before the changes that it led to; the intervals are 95 % and exact. A second one with new strategies has not been made yet. See [how it is checked](methods/leakage.md#how-it-is-checked).

## Models

| | Target | Measured | |
|---|---|---|---|
| Ranges of 90 % around the boosted trees hold | 88 to 92 % | **90.0 %** in each of four kinds of markets (every interval within 89.9 to 90.1 %) | reached |
| The same ranges in calm, usual and stormy times | none | **88 to 89 %, 90 to 91 %, 91 to 92 %** | |
| Verdict against luck where there is no direction to find | at most 5 % | **0 of 960** markets (0 to 0.4 %) | reached |

Measured on 30 December 2026 at commit `f705c02`, whose [design](../studies/models_2.toml) was fixed before the run, in 400 synthetic markets for the volatility and 2,400 for the direction. Each has 4,000 bars, of which the last 2,500 count. Repeat it with `uv run python -m studies.models`; `--show` prints all tables. One market is one observation, and the brackets are 95 % intervals over the markets. Where the four kinds of weather are taken together, each has the same weight, and the error is computed inside of each. "Better" and "worse" are corrected for the number of comparisons. How the models work is in [models](methods/models.md).

**No real prices were used.** The figures hold for these synthetic markets.

**These figures replace the first ones, 30 December 2026.** A review found mistakes in the models: the number of trees was chosen with bars whose features contained the tested outcomes, and for other forecasts than those that were used; and the ranges did not have the guarantee that was claimed. The models were corrected and measured again with a new design and new seeds. The author had seen the first results. The first design and its result are in the history at commit `d1d98e7`. What changed, with other seeds, so that small differences mean nothing:

| | First study | This one |
|---|---|---|
| Trees minus adapted HAR regression, random-walk / clusters / heavy-tails / regimes | +0.0049 / +0.0029 / +0.0183 / −0.0024 | +0.0048 / +0.0031 / +0.0177 / −0.0031 |
| Ranges of 90 %, all bars | 90.0 % in every world | 90.0 % in every world |
| in calm times | 86.8 to 88.0 % | 88.0 to 88.8 % |
| in stormy times | 91.7 to 92.8 % | 90.7 to 91.8 % |
| in the true storms of `regimes` | 86.9 % | **84.6 %** |
| Interval score against the normal distribution | 2.5 to 4.2 % worse | 0.6 to 0.7 % worse |
| Trees right, momentum of 20 bars, 2.0 | 54.6 % | 54.8 % |
| Trees right, permuted markets | **49.7 %**, a miss | 49.8 % (49.7 to 50.0), no miss by the rule |
| Ways to answer that count for the verdict | 7 | 17 |

### Volatility of the next 5 bars

Loss of the boosted trees minus the loss of each baseline. Below 0 the trees are better. The unit is that of the loss, and no per cent.

| World | Always the mean | Last value | Exponential average | Adapted HAR regression | Best possible |
|---|---|---|---|---|---|
| random-walk | +0.0053 (+0.0049 to +0.0058), **worse** | −0.4462 (−0.4579 to −0.4346), better | −0.0274 (−0.0283 to −0.0266), better | +0.0048 (+0.0044 to +0.0053), **worse** | +0.0057 (+0.0052 to +0.0062) |
| clusters | −0.1207 (−0.1331 to −0.1083), better | −0.3390 (−0.3483 to −0.3298), better | −0.0065 (−0.0072 to −0.0059), better | +0.0031 (+0.0021 to +0.0042), **worse** | +0.0082 (+0.0075 to +0.0090) |
| heavy-tails | +0.0214 (+0.0196 to +0.0232), **worse** | −0.9699 (−1.0036 to −0.9363), better | −0.0705 (−0.0747 to −0.0663), better | +0.0177 (+0.0159 to +0.0195), **worse** | +0.0231 (+0.0213 to +0.0250) |
| regimes | −0.3380 (−0.3504 to −0.3257), better | −0.4262 (−0.4434 to −0.4091), better | −0.0377 (−0.0416 to −0.0338), better | −0.0031 (−0.0086 to +0.0024), no difference shown | +0.0499 (+0.0466 to +0.0533) |

- **The boosted trees never beat the regression.** They lose to it in three of four worlds, and in the fourth no difference can be shown.
- **Volatility can be forecast where it changes.** Of the gain over the mean that is possible at all, the trees reach 94 % with clusters and 87 % with regimes, the regression 96 % and 86 %.
- **Where it does not change, learning costs something.** In `random-walk` and `heavy-tails` the mean is the truth. The trees cannot give it: without a single tree their forecast is the exponential average times one number. On average 41 and 38 trees were grown there.

### Ranges for the move over the next 5 bars

What the ranges of 90 % around the boosted trees held. The regime is the one that was known at the time of the forecast.

| World | Range | All | Calm | Usual | Stormy |
|---|---|---|---|---|---|
| random-walk | calibrated | 90.0 % (90.0 to 90.1) | 88.6 % (88.4 to 88.9) | 90.3 % (90.0 to 90.5) | 91.2 % (91.0 to 91.4) |
| clusters | calibrated | 90.0 % (89.9 to 90.1) | 88.8 % (88.5 to 89.1) | 90.3 % (90.1 to 90.6) | 91.0 % (90.7 to 91.2) |
| heavy-tails | calibrated | 90.0 % (90.0 to 90.1) | 88.0 % (87.7 to 88.3) | 90.4 % (90.1 to 90.7) | 91.8 % (91.5 to 92.0) |
| regimes | calibrated | 90.0 % (89.9 to 90.1) | 88.2 % (87.9 to 88.5) | 91.3 % (91.0 to 91.5) | 90.7 % (90.4 to 90.9) |
| random-walk | normal | 89.6 % (89.4 to 89.8) | 88.5 % (88.1 to 88.8) | 89.8 % (89.5 to 90.1) | 90.5 % (90.2 to 90.8) |
| clusters | normal | 90.1 % (89.9 to 90.3) | 89.4 % (89.1 to 89.8) | 90.5 % (90.2 to 90.8) | 90.4 % (90.1 to 90.7) |
| heavy-tails | normal | 90.2 % (90.0 to 90.4) | 88.5 % (88.2 to 88.9) | 90.5 % (90.2 to 90.8) | 91.5 % (91.2 to 91.8) |
| regimes | normal | 90.4 % (90.2 to 90.6) | 89.3 % (88.9 to 89.7) | 91.8 % (91.5 to 92.1) | 90.4 % (90.0 to 90.7) |

- **At 90 % the calibration brings nothing for the boosted trees.** The plain normal distribution reaches the target, too. By the interval score, which counts width and misses, the calibrated ranges are 0.6 to 0.7 % worse in all four worlds.
- It helps at other levels: the normal ranges of 50 % held 53.8 % with heavy tails, the calibrated ones 50.0 %.
- **It repairs forecasts that are bad.** Around the last value the normal ranges held 80 to 84 %, the calibrated ones 90 %. They do it with more width, and their score is worse here as well.
- The 90 % hold over all bars and not for each kind of bar. Of the true states of `regimes`, which nobody knows at the time, the calibrated ranges held 91.4 % (91.2 to 91.5) in calm and **84.6 %** (84.2 to 85.0) in stormy ones, the normal ones 92.1 % and 83.9 %.
- **This is measured and not guaranteed.** What the method guarantees over 2,500 bars is [too weak](methods/models.md#range) to promise it.

What every model held at 90 %, in per cent, for all / calm / usual / stormy bars:

| World | Model | Calibrated | Normal |
|---|---|---|---|
| random-walk | always the mean | 90.0 / 89.5 / 90.2 / 90.4 | 89.7 / 89.5 / 89.8 / 89.9 |
| random-walk | last value | 90.1 / 83.1 / 91.2 / 96.0 | 83.8 / 75.0 / 84.7 / 91.9 |
| random-walk | exponential average | 90.0 / 85.2 / 90.7 / 94.3 | 88.8 / 84.1 / 89.4 / 93.1 |
| random-walk | adapted HAR regression | 90.0 / 89.3 / 90.2 / 90.6 | 89.9 / 89.5 / 89.9 / 90.2 |
| random-walk | boosted trees | 90.0 / 88.6 / 90.3 / 91.2 | 89.6 / 88.5 / 89.8 / 90.5 |
| clusters | always the mean | 90.0 / 95.4 / 91.5 / 83.3 | 90.1 / 96.0 / 91.9 / 82.6 |
| clusters | last value | 90.0 / 86.8 / 90.6 / 92.8 | 84.4 / 80.3 / 85.1 / 88.1 |
| clusters | exponential average | 90.0 / 87.8 / 90.6 / 91.8 | 89.2 / 87.4 / 89.8 / 90.5 |
| clusters | adapted HAR regression | 90.0 / 90.1 / 90.0 / 89.8 | 90.0 / 90.5 / 90.1 / 89.2 |
| clusters | boosted trees | 90.0 / 88.8 / 90.3 / 91.0 | 90.1 / 89.4 / 90.5 / 90.4 |
| heavy-tails | always the mean | 90.0 / 89.6 / 90.1 / 90.5 | 90.6 / 90.5 / 90.7 / 90.7 |
| heavy-tails | last value | 90.1 / 84.7 / 91.2 / 94.7 | 80.2 / 71.5 / 81.3 / 88.0 |
| heavy-tails | exponential average | 90.0 / 84.1 / 90.7 / 95.4 | 88.2 / 82.1 / 88.8 / 94.1 |
| heavy-tails | adapted HAR regression | 90.0 / 89.1 / 90.0 / 90.9 | 90.9 / 90.4 / 90.9 / 91.4 |
| heavy-tails | boosted trees | 90.0 / 88.0 / 90.4 / 91.8 | 90.2 / 88.5 / 90.5 / 91.5 |
| regimes | always the mean | 90.0 / 95.9 / 94.5 / 79.2 | 91.4 / 98.2 / 96.2 / 79.6 |
| regimes | last value | 90.1 / 85.8 / 92.0 / 92.7 | 83.3 / 77.8 / 85.9 / 86.8 |
| regimes | exponential average | 90.0 / 86.6 / 92.0 / 91.7 | 88.9 / 85.9 / 91.1 / 90.0 |
| regimes | adapted HAR regression | 89.9 / 89.4 / 91.8 / 88.8 | 90.5 / 90.7 / 92.5 / 88.5 |
| regimes | boosted trees | 90.0 / 88.2 / 91.3 / 90.7 | 90.4 / 89.3 / 91.8 / 90.4 |

### Direction of the next bar

Share of right answers among those that were given, all four kinds of weather together. The last column follows the planted signal itself in every bar. It is no upper limit for a model that may abstain, because such a model can choose its bars. The planted signals have the stated annual Sharpe ratio before costs.

| Planted | Always up | Last move | Average of moves | Logistic regression | with abstention | Boosted trees | with abstention | Follower of the signal, all bars |
|---|---|---|---|---|---|---|---|---|
| nothing | 50.0 % | 50.0 % | 50.0 % | 50.0 % | 50.1 % | 50.0 % (49.9 to 50.1) | 49.8 % (49.4 to 50.2) |  |
| hidden, 3.0 | 49.9 % | 50.0 % | 50.0 % | 49.9 % | 49.4 % | 50.0 % (49.8 to 50.1) | 50.1 % (49.6 to 50.5) | 58.9 % |
| nothing, permuted | 50.1 % | 50.0 % | 49.9 % | 50.0 % | 49.9 % | 49.8 % (49.7 to 50.0) | 49.5 % (49.1 to 50.0) |  |
| nothing but a drift, redrawn | 50.1 % | 50.0 % | 49.9 % | 50.1 % | 50.1 % | 50.3 % (50.2 to 50.4) | 50.1 % (49.7 to 50.5) |  |
| nothing, fair signs | 50.1 % | 50.0 % | 49.9 % | 50.1 % | 49.8 % | 50.0 % (49.8 to 50.1) | 49.9 % (49.5 to 50.4) |  |
| momentum of 20 bars, 1.0 | 49.9 % | 50.4 % | 52.3 % | 51.2 % | 51.1 % | 50.9 % (50.7 to 51.0) | 51.4 % (51.1 to 51.7) | 53.0 % |
| momentum of 20 bars, 2.0 | 49.8 % | 51.2 % | 55.1 % | 54.2 % | 54.9 % | 54.8 % (54.6 to 54.9) | 55.3 % (55.1 to 55.6) | 56.1 % |
| momentum of 20 bars, 3.0 | 49.8 % | 52.1 % | 57.8 % | 57.2 % | 57.9 % | 58.1 % (58.0 to 58.3) | 58.4 % (58.3 to 58.6) | 58.9 % |
| momentum of 30 bars, 2.0 | 49.7 % | 51.0 % | 55.1 % | 53.9 % | 54.6 % | 53.5 % (53.3 to 53.6) | 53.8 % (53.5 to 54.0) | 56.0 % |
| reversal of 10 bars, 2.0 | 50.0 % | 49.0 % | 46.5 % | 53.7 % | 54.6 % | 54.9 % (54.7 to 55.1) | 55.4 % (55.2 to 55.6) | 56.0 % |

Right answers of the boosted trees minus those of the others, per 100 bars, without abstention:

| Planted | Always up | Last move | Average of moves | Logistic regression |
|---|---|---|---|---|
| momentum of 20 bars, 1.0 | +0.93 (+0.71 to +1.16), better | +0.43 (+0.24 to +0.63), better | −1.43 (−1.59 to −1.27), **worse** | −0.36 (−0.52 to −0.21), **worse** |
| momentum of 20 bars, 2.0 | +4.93 (+4.67 to +5.19), better | +3.56 (+3.36 to +3.77), better | −0.32 (−0.46 to −0.19), **worse** | +0.56 (+0.42 to +0.71), better |
| momentum of 20 bars, 3.0 | +8.31 (+8.00 to +8.62), better | +6.01 (+5.84 to +6.18), better | +0.36 (+0.26 to +0.46), better | +0.98 (+0.88 to +1.08), better |
| momentum of 30 bars, 2.0 | +3.80 (+3.48 to +4.11), better | +2.47 (+2.26 to +2.68), better | −1.59 (−1.73 to −1.44), **worse** | −0.46 (−0.59 to −0.33), **worse** |
| reversal of 10 bars, 2.0 | +4.92 (+4.74 to +5.11), better | +5.92 (+5.70 to +6.14), better | +8.44 (+8.19 to +8.70), better | +1.15 (+1.02 to +1.28), better |

- **A simple average of past moves beats the trees in three of the four worlds with momentum.** It suits momentum by its nature. With reversal it is wrong more often than right, and the trees are not told which of the two it is.
- **A signal that is not in the prices is not found.** Its follower is right in 58.9 % of the bars, the trees in 50.0 %.

#### The miss in permuted markets

In the first study both models were right in less than half of the bars of permuted markets, 49.7 % and 49.8 %, and the rule counted this as a miss. It stays one. The explanation was that a return which was used up cannot come again. It had not been tested, so this study has three controls that are made of the same source markets.

| Control | Logistic regression | Boosted trees |
|---|---|---|
| permuted: each return once | 50.0 % (49.9 to 50.1) | 49.8 % (49.7 to 50.0) |
| redrawn: the same returns with replacement | 50.1 % (50.0 to 50.2) | 50.3 % (50.2 to 50.4) |
| signs from a fair coin | 50.1 % (49.9 to 50.2) | 50.0 % (49.8 to 50.1) |

- **The explanation is not confirmed.** With the correction for the number of comparisons, no model is shown to be below one half in any control, so the miss did not come back. The regression shows nothing at all.
- The trees point in the expected direction: 0.47 points (0.31 to 0.63) fewer right answers in permuted markets than in redrawn ones of the same source. This comparison was made after the run. Redrawn markets also keep the drift of their source, which can be found, so the difference has two possible reasons. Against fair signs it is 0.14 points (−0.03 to 0.31).

### Abstention

Share of bars with an answer, and how many of these answers were right, by the threshold:

| Planted | Model | 0 % | 50 % | 80 % | **90 %** | 95 % | 99 % |
|---|---|---|---|---|---|---|---|
| nothing | boosted trees with abstention | 95.8 %: 50.0 % | 50.2 %: 50.0 % | 20.1 %: 50.0 % | 9.1 %: 49.8 % | 4.5 %: 50.0 % | 0.8 %: 50.0 % |
| hidden, 3.0 | boosted trees with abstention | 95.9 %: 50.0 % | 50.5 %: 50.0 % | 19.8 %: 49.9 % | 8.8 %: 50.1 % | 4.4 %: 50.1 % | 0.8 %: 51.5 % |
| momentum of 20 bars, 1.0 | boosted trees with abstention | 96.8 %: 50.5 % | 59.7 %: 50.6 % | 30.9 %: 51.1 % | 18.1 %: 51.4 % | 11.4 %: 51.5 % | 4.0 %: 52.1 % |
| momentum of 20 bars, 2.0 | logistic regression with abstention | 98.3 %: 53.5 % | 77.4 %: 54.2 % | 57.1 %: 54.7 % | 44.5 %: 54.9 % | 36.0 %: 55.0 % | 21.2 %: 55.3 % |
| momentum of 20 bars, 2.0 | boosted trees with abstention | 98.6 %: 54.1 % | 82.5 %: 54.7 % | 65.8 %: 55.1 % | 54.1 %: 55.3 % | 45.3 %: 55.5 % | 28.7 %: 55.6 % |
| momentum of 20 bars, 3.0 | boosted trees with abstention | 99.6 %: 57.7 % | 94.5 %: 58.0 % | 88.6 %: 58.2 % | 83.4 %: 58.4 % | 78.7 %: 58.5 % | 66.4 %: 58.6 % |
| reversal of 10 bars, 2.0 | boosted trees with abstention | 98.7 %: 54.5 % | 83.4 %: 54.9 % | 66.9 %: 55.2 % | 55.0 %: 55.4 % | 45.8 %: 55.5 % | 28.2 %: 55.6 % |

Where there is something to find, the answers get a little better the fewer there are. Where there is nothing, a model with the threshold of 90 % still speaks in 8 to 11 % of the bars, and is right in half of them. An opinion alone is therefore no sign of skill. The 51.5 % at the threshold of 99 % with a hidden signal have an interval of 50.2 to 52.8 %, which is not corrected for the many numbers in this table.

### In the engine

Annual Sharpe ratio over the judged bars after costs, with 95 % intervals over the markets, and how often both tests speak against luck for the best of all 17 ways to answer that are compared. Ways with the same answers in every bar count once in the ledger, so there were 14 to 17 trials:

| Planted | Average of moves | Logistic regression | Boosted trees | Not explained by luck alone |
|---|---|---|---|---|
| nothing | −0.30 ± 0.05 | −0.53 ± 0.04 | −0.16 ± 0.05 | 0 of 240 (0 to 1.5 %) |
| hidden, 3.0 | −0.27 ± 0.05 | −0.55 ± 0.05 | −0.20 ± 0.04 | 0 of 240 (0 to 1.5 %) |
| nothing, permuted | −0.28 ± 0.04 | −0.59 ± 0.04 | −0.27 ± 0.04 | 0 of 240 (0 to 1.5 %) |
| nothing but a drift, redrawn | −0.27 ± 0.04 | −0.55 ± 0.04 | −0.13 ± 0.04 | 0 of 240 (0 to 1.5 %) |
| nothing, fair signs | −0.29 ± 0.04 | −0.55 ± 0.05 | −0.20 ± 0.05 | 0 of 240 (0 to 1.5 %) |
| momentum of 20 bars, 1.0 | +0.56 ± 0.04 | −0.08 ± 0.05 | +0.02 ± 0.05 | 0.8 % (0.1 to 3.0) |
| momentum of 20 bars, 2.0 | +1.50 ± 0.05 | +1.01 ± 0.06 | +1.25 ± 0.06 | 50.8 % (44.3 to 57.3) |
| momentum of 20 bars, 3.0 | +2.50 ± 0.05 | +2.19 ± 0.06 | +2.58 ± 0.06 | 98.8 % (96.4 to 99.7) |
| momentum of 30 bars, 2.0 | +1.48 ± 0.05 | +0.96 ± 0.05 | +0.86 ± 0.06 | 40.4 % (34.2 to 46.9) |
| reversal of 10 bars, 2.0 | −1.52 ± 0.04 | +0.73 ± 0.04 | +1.10 ± 0.05 | 0 of 240 (0 to 1.5 %) |

What abstention itself brings shows only if the same calibrated chance is followed with and without the threshold, at the same costs:

| Planted | Regression, always | only if sure | difference | Trees, always | only if sure | difference |
|---|---|---|---|---|---|---|
| nothing | −0.71 ± 0.05 | −0.50 ± 0.04 | +0.21 ± 0.06 | −0.25 ± 0.05 | −0.22 ± 0.04 | +0.03 ± 0.05 |
| momentum of 20 bars, 1.0 | −0.43 ± 0.06 | −0.39 ± 0.05 | +0.04 ± 0.06 | −0.14 ± 0.05 | −0.14 ± 0.05 | +0.00 ± 0.05 |
| momentum of 20 bars, 2.0 | +0.74 ± 0.07 | +0.59 ± 0.07 | −0.15 ± 0.05 | +1.02 ± 0.07 | +0.89 ± 0.07 | −0.13 ± 0.04 |
| momentum of 20 bars, 3.0 | +2.01 ± 0.07 | +2.00 ± 0.07 | −0.01 ± 0.03 | +2.43 ± 0.07 | +2.39 ± 0.07 | −0.04 ± 0.02 |
| momentum of 30 bars, 2.0 | +0.71 ± 0.07 | +0.58 ± 0.07 | −0.12 ± 0.05 | +0.55 ± 0.08 | +0.44 ± 0.07 | −0.11 ± 0.05 |
| reversal of 10 bars, 2.0 | +0.47 ± 0.06 | +0.31 ± 0.05 | −0.16 ± 0.05 | +0.93 ± 0.06 | +0.71 ± 0.06 | −0.22 ± 0.04 |

- **Abstention lowers the Sharpe ratio where there is a strong signal to find.** For the trees it costs 0.04 to 0.22. More of the answers are right, but the bars without one earn nothing.
- Where there is nothing to find, the ratio of the regression is better by about 0.2 with the threshold. For the trees no difference is shown.
- With reversal of 10 bars the trees keep a ratio of 1.1 after costs, and the verdict spoke against luck in 0 of 240 markets (0 to 1.5 %). Why was not examined.

### The market of the page

One synthetic market of weekly bars, whose seed was fixed as that of the first market of this study before anything was seen. The models learned for 700 weeks and were judged on 1,000.

| | All | Calm | Usual | Stormy |
|---|---|---|---|---|
| Ranges of 50 % held | 48.8 % | 45.6 % | 50.9 % | 50.3 % |
| Ranges of 80 % held | 78.3 % | 77.6 % | 78.4 % | 78.9 % |
| Ranges of 90 % held | 88.2 % | 87.6 % | 87.5 % | 89.6 % |
| Ranges of 95 % held | 92.7 % | 93.6 % | 90.9 % | 93.4 % |

- The ranges of 90 % held 88.2 %, those of 95 % only 92.7 %.
- **The model is no better than "always up" here.** Without abstention it was right in 512 of 1,000 weeks, always up in 516.
- It had an opinion in 258 weeks, and 138 of them were right.

## How often the verdict is wrong

The second study is not finished. Its [design](../studies/error_rates_2.toml) was committed before the main run.

### The first study

30 December 2026, design at commit `9715fe9`. It found wrong verdicts in 2.1 %, 1.5 % and 0.8 % of the runs with 10, 100 and 1,000 trials, and a true Sharpe ratio of 2 over 2,500 returns in 95.6 % and 88.6 % of the runs with 10 and 100 trials. These figures were replaced because a review showed that both tests were too sure of returns that depend on each other, and that hidden trials could be watered down. Both were changed, and the study did not contain either case.
