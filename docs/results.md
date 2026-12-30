# Results

Measured values next to the targets of the plan. So far there are two.

## Speed of the engine

| | Target | Measured | |
|---|---|---|---|
| 10,000 variants over 50,000 bars, 12 threads, without compiling | at most 10 s | **2.0 s** (1.9 to 2.1 s) | reached |

Median of five runs, with the fastest and the slowest in brackets. Measured on 30 December 2026 at commit `8f05c92` with `just bench` at a priority below normal, on an AMD Ryzen 5 7600 (6 cores, 12 threads) with 32 GB, Windows 11, Python 3.13.18, NumPy 2.5.5 and Numba 0.68.1.

- **Compiling takes about 0.7 s** on the first call after a change of the code and is not part of the figures. Later starts load the compiled code from a file.
- The run contains costs with slippage, all metrics, the check of every signal, buy-and-hold, and the entry in the trial ledger. Before there was a ledger it took 0.89 s: the checksums of 4 GB of signals need more time than the engine.
- The signals lay ready in memory: 160 different rows of random positions, used again and again, because 10,000 rows would need 4 GB.
- With moving averages that are computed on the way, the same run takes 3.5 s (3.5 to 3.7 s). The signals of a strategy are computed with one Numba thread, which costs about half a second here.
- An earlier run of almost the same code took 4.0 s with one thread and 0.94 s with six. More than six threads bring nothing, as the processor has six cores.

Results are the same to the last bit with 1 and 12 threads; a test checks that.

## Look-ahead detector

| | Target | Measured | |
|---|---|---|---|
| Leaking strategies that are found | 12 of 12 | **17 of 17**, in each of 80 synthetic markets | reached |
| Clean strategies with an alarm | 0 of 12 | **0 of 17**, in each of 80 synthetic markets | reached |

Repeat it with `uv run python -m studies.leaks`. The strategies were written together with the detector, so this is no estimate for strategies of others: see [how it is checked](methods/leakage.md#how-it-is-checked).
