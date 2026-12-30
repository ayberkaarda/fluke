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
| 90 % intervals of the models, all bars | hold 88 to 92 % | **90.0 %** in each of four kinds of synthetic markets (89.9 to 90.1) | [reached](#models) |
| The same for each regime | published, no target | 88 to 89 % in calm, 90 to 91 % in usual and 91 to 92 % in stormy times; **84.6 %** in the true storms of one world | [published](#ranges-for-the-move-over-the-next-5-bars) |
| 10,000 variants over 50,000 bars, 12 threads | at most 10 s | **3.4 s** (2.6 to 4.8) | [reached](#speed-of-the-engine) |
| Race of 1,000 strategies in the browser | 60 pictures per second on a mid-range laptop | **60** on a desktop computer, 55 with a processor slowed down to a quarter; no laptop was tried | [partly](#speed-of-the-lab) |
| First load of the lab | at most 250 KB compressed | **203 KB**, all files of the site together | [reached](#speed-of-the-lab) |

Then there is a study [on real returns](#well-known-rules-on-real-returns). It has no target. Its verdicts are "not explained by luck alone" for 1926 to 1989, which does not mean that anybody could have earned it, and "consistent with luck" for 1990 to 2026, which does not mean that there is nothing.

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

## Speed of the lab

Measured on 30 December 2026 at commit `4b68635`, on the same computer, with the built site in browsers without a window (Chromium 161, Firefox 162).

| Race of 1,000 rules, first 7 seconds | Pictures per second | Pictures that took longer than 25 ms |
|---|---:|---:|
| Chromium, 1440 px wide, as dots or as lines | 60 | 0 of 422 each |
| Firefox, 1440 px wide, as dots or as lines | 64 | 0 of 451 and 0 of 452 |
| Chromium, processor slowed down 4 times, dots | 55 | 33 of 399 |
| Chromium, processor slowed down 4 times, lines | 60 | 0 of 423 |
| Chromium, 390 px wide, processor slowed down 6 times, dots | 53 | 51 of 381 |
| Chromium, 390 px wide, processor slowed down 6 times, lines | 60 | 0 of 424 |

Each row is a single run. A slowed down processor is no laptop and no phone, so the target is only shown for this computer. Without a window there is no screen that sets the pace, which is why Firefox can be above 60.

How long the engine takes, as the median of five runs of `pnpm --dir lab bench`, in seconds:

| | Chromium | Firefox |
|---|---:|---:|
| Race of 1,000 rules over 1,260 returns | 0.16 | 0.16 |
| Verdict on 84 rules | 0.28 | 0.29 |
| Verdict on the best of 1,000 rules | 2.71 | 2.50 |
| Luck of 84 rules in 1,000 markets | 0.67 | 0.61 |

All files of the site have 203 KB compressed, with the font and the forecast. A browser test fails at 250 KB.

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
| after costs, with a 90 % interval that is not corrected for the choice of the winner | 1.16 (0.92 to 1.39) | 0.71 (0.37 to 1.04) |
| What the best of 720 shows by luck, by the deflated ratio | 0.60 | 0.86 |
| Reality check | p = 0.005, the lowest value possible here | p = 0.015 |
| Deflated Sharpe ratio | p = 0.0001 | p = 0.78 |
| Final period | 1.30 (0.79 to 1.80), p = 0.00004 | 0.22 (-0.26 to 0.70), p = 0.23 |
| Holding the same portfolio, search and final period | 0.67 and 1.07 | 0.66 and 0.55 |
| **Verdict** | **not explained by luck alone** | **consistent with luck** |

All ratios are annual. Two periods have two verdicts. If there were only luck in both, and if the tests keep their level of 5 % on such data, at least one would be against luck in at most 10 % of the cases. The [level was measured](#how-often-the-verdict-is-wrong) in synthetic markets, not in these.

### Beside worlds of luck

In 500 worlds the days are in a random order, the same one for all ten portfolios. In 500 others, blocks of 20 days are drawn with replacement. Patterns within a block survive. Some days come several times and others never, so the rise and the volatility of each world differ from the real ones, too. The columns show the middle of the worlds with their 5 % and 95 % points, and p, how often a world reaches at least the real value. The smallest possible p is 0.002.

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
- **Worlds that keep the order within 20 days come close to it.** Their middle result is 0.96, the real one is 1.16; in the final period it is 1.20 and 1.30, and no difference from the real result is shown (p = 0.090 and 0.375). This fits patterns of less than a month, but it does not measure how much comes from them, because these worlds change the rise and the volatility as well. One known reason for such patterns is that many stocks were not traded each day, so that the index follows its own past while nobody could trade at its prices. The study cannot tell this from anything else.
- **The costs are too low for that time.** Both periods pay 0.05 % fee and 0.05 % spread, and slippage of 5 % of a usual daily move. Trading was much more expensive before 1990. The fast rules would suffer most: at the assumed costs, momentum of 5 days in the same portfolio already falls from 1.68 to 1.05.
- **In the late returns no difference from a random order is shown.** One random order in seven gives at least the real result, and in the final period the winner has a lower ratio than the portfolio itself. The two tests disagree here: the reality check alone says p = 0.015.
- "Consistent with luck" is weak evidence. The deflated ratio took 0.86 off, more than the winner reached, so an edge of this size could not have been found among so many trials.
- **The deflated ratio is an approximation across portfolios.** The reality check looks at all trials of a portfolio together and multiplies its p-value by the number of portfolios. The deflated ratio only adds up how many independent trials each portfolio is worth, as if the portfolios had nothing in common, and takes the spread from the family of the winner. The first part counts too many, because the portfolios move together, and errs towards "consistent with luck". The second can err in both directions. Neither verdict here depends on the first: with only the 72 trials in the portfolio of the winner, p would be below 0.00001 instead of 0.00006 in the early period, and 0.42 instead of 0.78 in the late one.
- **These data are not untouched.** Such rules were published for US stocks in 1992, and others have searched the same returns for decades. Their trials are in no ledger here, so the early verdict cannot mean that the rules were found without luck. The final period of the early part was already known to those authors.
- Interest on cash, the cost of borrowing for short positions and taxes are left out. The ten portfolios resemble each other, and the tests treat each as one more chance, which is strict.
- Two expectations of the design did not come true. It called "consistent with luck" the likely answer whatever the data are, and it expected that a rule can pass because the market rises. The rise alone did not lead to a single wrong verdict in 1,000 worlds, though it lifts the best result to about 0.4 to 0.6.
- Nothing here says anything about future returns.

### How it was made

The returns are the ten value-weighted daily industry portfolios of the [Kenneth R. French data library](data.md), as downloaded on 30 December 2026. They are not part of the repository, and neither is the ledger. The [design](../studies/industries.toml) with the rules, the periods, the costs and the seeds was committed at `30cd625`, before any result on these returns had been seen, and nothing was changed after it. The program was written with made-up markets. The run took 153 minutes with 6 processes below normal priority. All published figures are in [industries.json](../studies/industries.json). All ten portfolios have the same days. A later version of the engine counts a capital of at most a millionth as lost; that cannot have changed a figure, because no variant could lose more than 30 % in one bar.

Repeat it with `uv run fluke data french --industries 10 --accept-terms` and `uv run fluke study industries`. It refuses a file that has changed since, and it refuses to open the final period a second time on the same computer.
