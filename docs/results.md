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
| Ranges of 90 % around the boosted trees hold | 88 to 92 % | **90.0 %** in each of four kinds of markets (every interval within 90.0 to 90.1 %) | reached |
| The same ranges in calm, usual and stormy times | none | **87 to 88 %, 90 to 91 %, 92 to 93 %** | |
| Verdict against luck where there is no direction to find | at most 5 % | **0 of 720** markets (0 to 0.5 %) | reached |

Measured on 30 December 2026 at commit `83320dd`, whose [design](../studies/models.toml) was fixed before the run, in 400 synthetic markets for the volatility and 1,920 for the direction. Each has 4,000 bars, of which the last 2,500 count. Repeat it with `uv run python -m studies.models`; `--show` prints all tables. One market is one observation, and the brackets are 95 % intervals over the markets. "Better" and "worse" are corrected for the number of comparisons. How the models work is in [models](methods/models.md).

**No real prices were used.** The figures hold for these synthetic markets.

### Volatility of the next 5 bars

Loss of the boosted trees minus the loss of each baseline. Below 0 the trees are better, and 0.01 is about one per cent.

| World | Always the mean | Last value | Exponential average | HAR regression | Best possible |
|---|---|---|---|---|---|
| random-walk | +0.0052 (+0.0048 to +0.0056), **worse** | −0.4423 (−0.4522 to −0.4325), better | −0.0269 (−0.0276 to −0.0262), better | +0.0049 (+0.0044 to +0.0053), **worse** | +0.0055 (+0.0051 to +0.0059) |
| clusters | −0.1222 (−0.1345 to −0.1099), better | −0.3429 (−0.3539 to −0.3319), better | −0.0070 (−0.0077 to −0.0064), better | +0.0029 (+0.0019 to +0.0038), **worse** | +0.0080 (+0.0073 to +0.0087) |
| heavy-tails | +0.0216 (+0.0193 to +0.0239), **worse** | −0.9569 (−0.9938 to −0.9200), better | −0.0695 (−0.0740 to −0.0650), better | +0.0183 (+0.0162 to +0.0205), **worse** | +0.0233 (+0.0211 to +0.0255) |
| regimes | −0.3287 (−0.3414 to −0.3160), better | −0.4298 (−0.4466 to −0.4131), better | −0.0395 (−0.0435 to −0.0354), better | −0.0024 (−0.0052 to +0.0005), no difference shown | +0.0498 (+0.0467 to +0.0528) |

- **The boosted trees never beat the HAR regression.** They lose to it in three of four worlds, and in the fourth no difference can be shown.
- **Volatility can be forecast where it changes.** Of the gain over the mean that is possible at all, the trees reach 94 % with clusters and 87 % with regimes, the regression 96 % and 86 %.
- **Where it does not change, learning costs something.** In `random-walk` and `heavy-tails` the mean is the truth. The purged folds still chose 39 and 31 trees on average, where 0 would have been right.

### Ranges for the move over the next 5 bars

What the ranges of 90 % around the boosted trees held. The regime is the one that was known at the time of the forecast.

| World | Range | All | Calm | Usual | Stormy |
|---|---|---|---|---|---|
| random-walk | calibrated | 90.0 % (90.0 to 90.1) | 88.0 % (87.7 to 88.3) | 90.4 % (90.1 to 90.6) | 91.7 % (91.5 to 91.9) |
| clusters | calibrated | 90.0 % (90.0 to 90.0) | 87.2 % (87.0 to 87.5) | 90.4 % (90.1 to 90.6) | 92.5 % (92.2 to 92.7) |
| heavy-tails | calibrated | 90.0 % (90.0 to 90.1) | 86.9 % (86.6 to 87.3) | 90.5 % (90.2 to 90.7) | 92.8 % (92.6 to 93.1) |
| regimes | calibrated | 90.0 % (90.0 to 90.1) | 86.8 % (86.5 to 87.0) | 91.2 % (90.9 to 91.5) | 92.4 % (92.2 to 92.6) |
| random-walk | normal | 89.8 % (89.6 to 89.9) | 88.9 % (88.5 to 89.3) | 90.1 % (89.8 to 90.4) | 90.3 % (90.0 to 90.6) |
| clusters | normal | 90.0 % (89.8 to 90.2) | 88.9 % (88.6 to 89.2) | 90.2 % (89.9 to 90.5) | 90.8 % (90.5 to 91.1) |
| heavy-tails | normal | 90.3 % (90.1 to 90.5) | 88.9 % (88.6 to 89.3) | 90.5 % (90.2 to 90.8) | 91.5 % (91.1 to 91.8) |
| regimes | normal | 90.3 % (90.1 to 90.5) | 88.9 % (88.5 to 89.3) | 91.6 % (91.3 to 91.9) | 90.5 % (90.2 to 90.8) |

- **At 90 % the calibration brings nothing for the boosted trees.** The plain normal distribution reaches the target, too, and is closer to 90 % in calm and in stormy times. By the interval score, which counts width and misses, the calibrated ranges are 2.5 to 4.2 % worse in all four worlds.
- It helps at other levels: the normal ranges of 50 % held 53.8 % with heavy tails, the calibrated ones 50.1 %.
- **It repairs forecasts that are bad.** Around the last value the normal ranges held 80 to 84 %, the calibrated ones 90 %. They do it with more width, and their score is worse here as well.
- The 90 % hold over all bars and not for each kind of bar. Of the true states of `regimes`, which nobody knows at the time, the calibrated ranges held 90.8 % (90.7 to 90.9) in calm and **86.9 %** (86.5 to 87.3) in stormy ones, the normal ones 91.9 % and 83.7 %.

What every model held at 90 %, for all / calm / usual / stormy bars:

| World | Model | Calibrated | Normal |
|---|---|---|---|
| random-walk | always the mean | 90.0 / 88.7 / 90.3 / 91.0 | 89.9 / 89.7 / 90.2 / 89.8 |
| random-walk | last value | 90.0 / 83.1 / 91.2 / 95.9 | 83.8 / 74.8 / 85.0 / 91.9 |
| random-walk | exponential average | 90.0 / 84.7 / 90.9 / 94.5 | 89.0 / 84.2 / 89.8 / 93.2 |
| random-walk | HAR regression | 90.0 / 88.6 / 90.3 / 91.2 | 90.0 / 89.7 / 90.3 / 90.1 |
| random-walk | boosted trees | 90.0 / 88.0 / 90.4 / 91.7 | 89.8 / 88.9 / 90.1 / 90.3 |
| clusters | always the mean | 90.0 / 92.5 / 89.9 / 87.6 | 90.3 / 95.9 / 92.0 / 83.0 |
| clusters | last value | 90.0 / 86.2 / 90.6 / 93.2 | 84.3 / 79.7 / 84.8 / 88.3 |
| clusters | exponential average | 90.0 / 86.4 / 90.6 / 93.1 | 89.1 / 86.8 / 89.5 / 90.9 |
| clusters | HAR regression | 90.0 / 88.4 / 90.0 / 91.6 | 89.8 / 90.1 / 89.9 / 89.6 |
| clusters | boosted trees | 90.0 / 87.2 / 90.4 / 92.5 | 90.0 / 88.9 / 90.2 / 90.8 |
| heavy-tails | always the mean | 90.0 / 88.4 / 89.9 / 91.8 | 90.7 / 90.9 / 90.5 / 90.6 |
| heavy-tails | last value | 90.0 / 83.8 / 91.1 / 95.3 | 80.4 / 72.1 / 81.3 / 88.1 |
| heavy-tails | exponential average | 90.0 / 83.7 / 90.7 / 96.0 | 88.4 / 82.7 / 88.8 / 94.0 |
| heavy-tails | HAR regression | 90.0 / 88.1 / 89.9 / 92.2 | 91.0 / 90.9 / 90.7 / 91.4 |
| heavy-tails | boosted trees | 90.0 / 86.9 / 90.5 / 92.8 | 90.3 / 88.9 / 90.5 / 91.5 |
| regimes | always the mean | 90.1 / 91.6 / 91.9 / 86.7 | 91.6 / 98.0 / 96.4 / 80.0 |
| regimes | last value | 90.0 / 85.3 / 92.0 / 93.2 | 83.3 / 77.6 / 86.1 / 86.9 |
| regimes | exponential average | 90.0 / 85.5 / 91.8 / 93.3 | 88.9 / 85.8 / 91.1 / 90.2 |
| regimes | HAR regression | 90.0 / 87.7 / 91.5 / 91.1 | 90.5 / 90.5 / 92.4 / 88.6 |
| regimes | boosted trees | 90.0 / 86.8 / 91.2 / 92.4 | 90.3 / 88.9 / 91.6 / 90.5 |

### Direction of the next bar

Share of right answers among those that were given, all four kinds of weather together. "Best possible" follows the planted signal itself. The planted signals have the stated annual Sharpe ratio before costs.

| Planted | Always up | Last move | Average of moves | Logistic regression | with abstention | Boosted trees | with abstention | Best possible |
|---|---|---|---|---|---|---|---|---|
| nothing | 49.9 % | 49.9 % | 50.0 % | 49.9 % | 50.0 % | 49.9 % (49.8 to 50.1) | 49.9 % (49.5 to 50.3) | |
| nothing, permuted | 50.0 % | 49.9 % | 50.0 % | **49.8 %** (49.6 to 49.9) | 49.6 % | **49.7 %** (49.6 to 49.8) | 49.7 % (49.2 to 50.1) | |
| hidden, 3.0 | 50.1 % | 50.1 % | 50.0 % | 50.0 % | 50.0 % | 50.0 % (49.9 to 50.2) | 50.0 % (49.5 to 50.4) | 59.0 % |
| momentum of 20 bars, 1.0 | 49.7 % | 50.6 % | **52.2 %** | 51.1 % | 51.0 % | 50.7 % (50.6 to 50.9) | 51.0 % (50.7 to 51.3) | 53.0 % |
| momentum of 20 bars, 2.0 | 49.9 % | 51.3 % | **55.0 %** | 54.0 % | 54.9 % | 54.6 % (54.4 to 54.8) | 55.4 % (55.2 to 55.7) | 56.1 % |
| momentum of 20 bars, 3.0 | 49.8 % | 52.1 % | 57.9 % | 57.3 % | 58.2 % | 58.3 % (58.1 to 58.6) | 58.7 % (58.5 to 58.9) | 59.1 % |
| momentum of 30 bars, 2.0 | 50.0 % | 51.1 % | **55.1 %** | 54.0 % | 54.8 % | 53.6 % (53.4 to 53.8) | 54.2 % (53.9 to 54.5) | 56.0 % |
| reversal of 10 bars, 2.0 | 50.1 % | 49.0 % | 46.5 % | 53.7 % | 54.7 % | 55.0 % (54.8 to 55.2) | 55.7 % (55.5 to 55.9) | 56.0 % |

Right answers of the boosted trees minus those of the others, per 100 bars, without abstention:

| Planted | Always up | Last move | Average of moves | Logistic regression |
|---|---|---|---|---|
| momentum of 20 bars, 1.0 | +0.99 (+0.75 to +1.23), better | +0.18 (−0.03 to +0.39), no difference shown | −1.51 (−1.70 to −1.33), **worse** | −0.36 (−0.52 to −0.21), **worse** |
| momentum of 20 bars, 2.0 | +4.67 (+4.38 to +4.97), better | +3.34 (+3.11 to +3.57), better | −0.43 (−0.57 to −0.28), **worse** | +0.56 (+0.43 to +0.69), better |
| momentum of 20 bars, 3.0 | +8.58 (+8.23 to +8.92), better | +6.23 (+6.02 to +6.44), better | +0.43 (+0.32 to +0.53), better | +1.04 (+0.94 to +1.14), better |
| momentum of 30 bars, 2.0 | +3.62 (+3.30 to +3.95), better | +2.46 (+2.24 to +2.68), better | −1.48 (−1.62 to −1.35), **worse** | −0.39 (−0.51 to −0.27), **worse** |
| reversal of 10 bars, 2.0 | +4.85 (+4.63 to +5.07), better | +5.93 (+5.68 to +6.17), better | +8.44 (+8.14 to +8.75), better | +1.29 (+1.15 to +1.44), better |

- **A simple average of past moves beats the trees in three of the four worlds with momentum.** It suits momentum by its nature. With reversal it is wrong more often than right, and the trees are not told which of the two it is.
- **A signal that is not in the prices is not found.** Its follower is right in 59.0 % of the bars, every model in 50.0 %.
- **The rule for false findings was broken in the permuted markets**, for both models without abstention. They are right in *less* than half of the bars. This was not expected in the design. The likely reason is the permutation: a return that was used up cannot come again, so after many rises more falls are left. A check after the run agrees: whoever always names the more frequent side of the past is right in 48.9 % of a shuffled row with as many rises as falls, and in 50.0 % of the throws of a coin. The rule stays as it was, and the result counts as a miss.

### Abstention

Share of bars with an answer, and how many of these answers were right:

| Planted | Model | 0 % sure | 50 % | 80 % | **90 %** | 95 % | 99 % |
|---|---|---|---|---|---|---|---|
| nothing | boosted trees | 96 %: 50.0 % | 50 %: 50.0 % | 19 %: 49.9 % | 9 %: 49.9 % | 4 %: 49.5 % | 1 %: 48.5 % |
| hidden, 3.0 | boosted trees | 96 %: 50.0 % | 50 %: 50.1 % | 20 %: 50.0 % | 9 %: 50.0 % | 5 %: 50.1 % | 1 %: 50.1 % |
| momentum of 20 bars, 1.0 | boosted trees | 97 %: 50.5 % | 59 %: 50.7 % | 30 %: 50.8 % | 17 %: 51.0 % | 10 %: 51.2 % | 3 %: 51.2 % |
| momentum of 20 bars, 2.0 | boosted trees | 99 %: 54.1 % | 82 %: 54.7 % | 64 %: 55.1 % | 52 %: 55.4 % | 43 %: 55.6 % | 27 %: 55.9 % |
| momentum of 20 bars, 2.0 | logistic regression | 98 %: 53.5 % | 78 %: 54.1 % | 58 %: 54.6 % | 45 %: 54.9 % | 35 %: 55.2 % | 20 %: 55.4 % |
| momentum of 20 bars, 3.0 | boosted trees | 100 %: 57.9 % | 94 %: 58.2 % | 88 %: 58.5 % | 83 %: 58.7 % | 78 %: 58.8 % | 66 %: 59.0 % |
| reversal of 10 bars, 2.0 | boosted trees | 99 %: 54.5 % | 83 %: 55.1 % | 66 %: 55.5 % | 54 %: 55.7 % | 45 %: 55.8 % | 28 %: 56.1 % |

Where there is something to find, the answers get a little better the fewer there are. Where there is nothing, a model that has to be 90 % sure still speaks in 9 % of the bars, and is right in half of them. An opinion alone is therefore no sign of skill.

### In the engine

Annual Sharpe ratio over the judged bars after costs, with 95 % intervals over the markets, and how often both tests speak against luck for the best of the seven ways to answer:

| Planted | Average of moves | Logistic regression | Boosted trees | with abstention | Not explained by luck alone |
|---|---|---|---|---|---|
| nothing | −0.28 ± 0.04 | −0.56 ± 0.04 | −0.17 ± 0.05 | −0.24 ± 0.04 | 0 of 240 |
| nothing, permuted | −0.26 ± 0.04 | −0.64 ± 0.04 | −0.27 ± 0.04 | −0.20 ± 0.04 | 0 of 240 |
| hidden, 3.0 | −0.23 ± 0.04 | −0.58 ± 0.05 | −0.15 ± 0.04 | −0.19 ± 0.04 | 0 of 240 |
| momentum of 20 bars, 1.0 | +0.54 ± 0.05 | −0.09 ± 0.06 | +0.01 ± 0.06 | −0.16 ± 0.04 | 1.2 % (0.3 to 3.6) |
| momentum of 20 bars, 2.0 | +1.51 ± 0.04 | +0.99 ± 0.06 | +1.23 ± 0.06 | +0.83 ± 0.08 | 41.2 % (35.0 to 47.8) |
| momentum of 20 bars, 3.0 | +2.51 ± 0.05 | +2.20 ± 0.06 | +2.61 ± 0.06 | +2.40 ± 0.07 | 95.8 % (92.5 to 98.0) |
| momentum of 30 bars, 2.0 | +1.50 ± 0.05 | +1.00 ± 0.06 | +0.91 ± 0.07 | +0.47 ± 0.08 | 32.5 % (26.6 to 38.8) |
| reversal of 10 bars, 2.0 | −1.50 ± 0.05 | +0.71 ± 0.05 | +1.11 ± 0.05 | +0.73 ± 0.07 | 0 of 240 |

**Abstention lowers the Sharpe ratio wherever there is something to find.** More of the answers are right, but the bars without one earn nothing, and coming and going costs. With reversal the trees keep a ratio of 1.1 after costs, and the verdict still calls every market consistent with luck: 2,500 bars are too few for an edge of this size among seven trials.

## How often the verdict is wrong

The second study is not finished. Its [design](../studies/error_rates_2.toml) was committed before the main run.

### The first study

30 December 2026, design at commit `9715fe9`. It found wrong verdicts in 2.1 %, 1.5 % and 0.8 % of the runs with 10, 100 and 1,000 trials, and a true Sharpe ratio of 2 over 2,500 returns in 95.6 % and 88.6 % of the runs with 10 and 100 trials. These figures were replaced because a review showed that both tests were too sure of returns that depend on each other, and that hidden trials could be watered down. Both were changed, and the study did not contain either case.
