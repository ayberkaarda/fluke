# Results

Measured values next to the targets of the plan. So far there are three.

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

## How often the verdict is wrong

In worlds with nothing but luck, "not explained by luck alone" is wrong. The target is at most 5 % of the runs. It counts as reached if the upper end of the 95 % interval (Clopper-Pearson) is at most 5 %.

| Trials | Runs | Verdict wrong | Deflated Sharpe ratio alone | Reality check alone | If nobody counts the trials | |
|---|---|---|---|---|---|---|
| 10 | 24,000 | **2.1 %** (1.9 to 2.3) | 2.9 % (2.7 to 3.1) | 4.9 % (4.6 to 5.2) | 28.2 % (27.7 to 28.8) | reached |
| 100 | 24,000 | **1.5 %** (1.4 to 1.7) | 1.8 % (1.6 to 2.0) | 4.7 % (4.5 to 5.0) | 64.3 % (63.7 to 64.9) | reached |
| 1,000 | 24,000 | **0.8 %** (0.7 to 0.9) | 0.9 % (0.7 to 1.0) | 3.8 % (3.6 to 4.1) | 70.0 % (69.4 to 70.6) | reached |

Half of the runs have unrelated variants (coins), half have related ones (crossings of moving averages with neighbouring settings). There are four kinds of weather and lengths of 500, 1,250 and 2,500 returns, which makes 72 cells of 1,000 runs. No cell is above 5 % in a binomial test at 0.05/72, neither for the verdict nor for one of its two methods. The highest single cells are 4.9 % for the verdict, 6.8 % for the deflated ratio and 6.3 % for the reality check; among 72 cells some lie above 5 % by chance.

The verdict stays far below 5 % because the deflated Sharpe ratio is strict, above all for unrelated variants: there the verdict was wrong in less than 0.1 % of the runs, for related ones in 2.9 % (2.7 to 3.1). The [reason](methods/statistics.md#what-the-best-of-many-shows-by-luck) lies in its formula. This is not free, as the next table shows.

### How often a real edge is found

One of the variants is exactly the planted signal, a momentum rule of 20 bars. The others have different lookbacks. The Sharpe ratio is annual and before costs, a year has 252 bars, and each value comes from 1,600 runs, with an interval of at most 2.5 points to each side.

Verdict "not explained by luck alone", with the reality check alone in brackets:

| True Sharpe ratio | Trials | 500 returns | 1,250 | 2,500 | 5,000 |
|---|---|---|---|---|---|
| 0.5 | 10 | 1.8 % (6.2 %) | 0.9 % (5.6 %) | 1.1 % (10.0 %) | 0.5 % (13.3 %) |
| 0.5 | 100 | 0.7 % (4.4 %) | 0.4 % (5.9 %) | 0.7 % (8.2 %) | 0.2 % (12.8 %) |
| 1.0 | 10 | 6.3 % (16.6 %) | 10.2 % (31.6 %) | 15.9 % (55.0 %) | 30.5 % (83.5 %) |
| 1.0 | 100 | 4.4 % (14.8 %) | 6.3 % (25.6 %) | 9.8 % (48.2 %) | 20.2 % (79.8 %) |
| 1.5 | 10 | 16.2 % (35.0 %) | 35.4 % (69.6 %) | 65.9 % (94.5 %) | 92.2 % (99.8 %) |
| 1.5 | 100 | 11.2 % (33.7 %) | 27.6 % (65.3 %) | 51.7 % (91.4 %) | 85.8 % (99.9 %) |
| 2.0 | 10 | 33.4 % (58.5 %) | 71.5 % (93.1 %) | 95.6 % (99.9 %) | 99.9 % (100.0 %) |
| 2.0 | 100 | 25.6 % (53.8 %) | 56.9 % (92.0 %) | 88.6 % (99.6 %) | 99.5 % (100.0 %) |
| 3.0 | 10 | 75.1 % (91.9 %) | 99.4 % (99.9 %) | 100.0 % (100.0 %) | 100.0 % (100.0 %) |
| 3.0 | 100 | 63.6 % (90.2 %) | 95.8 % (99.9 %) | 99.8 % (100.0 %) | 100.0 % (100.0 %) |

- **Weak edges are missed.** With a true ratio of 1 and ten years of daily returns, the verdict speaks against luck in 15.9 % of the cases with 10 trials and in 9.8 % with 100. "Consistent with luck" does not mean that there is nothing.
- With a true ratio of 0.5, the verdict is hardly ever against luck, and more bars do not help. Costs are the reason: measured afterwards in 60 worlds of 5,000 bars with 10 trials, they leave about 0.28 of the 0.5. They also cost the fast rules much more than the slow ones, which spreads the trials apart. The deflated ratio takes this spread for luck and asks for about 0.4, which is more than the edge itself.
- The reality check alone would find much more and stays within 5 % as well. The rule with both was fixed before the study and is kept; the verdict shows the value of each method, so that the difference can be seen.
- These rates belong to this family of rules. With other rules, other signals or higher costs they are different.
- The methods disagreed in 19.2 % of all runs.

The [design](../studies/error_rates.toml) with its seeds and the rule for the target was committed before the main run, at commit `9715fe9`, and other seeds were used until then. Repeat it with `uv run python -m studies.error_rates`; it took 137 minutes with 10 processes below normal priority, on the computer named above, with other work beside it. All 232 cells are in [error_rates.json](../studies/error_rates.json). A small version runs with the tests.
