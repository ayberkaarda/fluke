# Trial ledger

The best of 1,000 coin tosses looks like skill. A result can only be judged together with the number of variants that were tried, also of those that were thrown away. The ledger keeps this number, and nobody has to remember it.

```python
from pathlib import Path

from fluke.engine import CostModel, backtest
from fluke.honesty.ledger import Ledger
from fluke.strategies import Momentum

ledger = Ledger.new(Path("study.ledger"))  # Later: Ledger(Path("study.ledger"))
costs = CostModel(fee=0.001, spread=0.0005, slippage=0.1)
result = backtest(market, Momentum((5, 20, 60)), costs, ledger)
result.trials  # How many variants this study has tested so far
```

Use one ledger for everything that belongs to the same question.

## Rules

1. `backtest` writes the variants first and computes afterwards. The entry is on the disk before the first result exists.
2. `backtest` and `open_final_period` are the only public functions that give results, and they do not work without a ledger. A test goes through all public functions of the package.
3. Signals that are refused as invalid are no trial, because nothing was learned from them. Buy-and-hold is a yardstick and no trial.

## What counts as one trial

A variant is known by a checksum of its signals, together with a checksum of the prices.

| Case | Counts |
|---|---|
| The same variant again | once, but each run has its own entry |
| The same signals under another name, or with other costs | once |
| Another parameter that gives the same signals at every bar | once |
| The same rule in another market | again |
| The same rule over some bars more or less | again |

`Results.trials` counts all markets of the study, `trials_in_market` only this one. If the best result was picked from several markets, or if the period was changed on the way, the first number is the right one. Both are read at the same moment. Trials that resemble each other are not independent; the [statistics](statistics.md#how-many-independent-trials-there-were) estimate how many there were.

**Not counted:** several costs, or several values for the bars per year, with the same signals. Both change the result, so the best one of several looks better than it should. Both are in the entry of each run.

## What it keeps

| Entry | Written | Content besides time, names and settings |
|---|---|---|
| Trials | before the results | 32 bytes for each variant; the first time in a market also 8 bytes for each bar that moved, at most 512 KiB |
| Results | after them | for each new variant with these costs the sums of its returns in 64 groups of neighbouring bars and their standard deviation, 260 bytes |
| Opening of a final period | before the first look | 8 bytes for each new bar |
| Outcome of a final period | after it | the p-value |

The [statistics](statistics.md#reality-check) need the results to test all trials together. The numbers for the bars tell whether bars are really new, by their time and return. Whoever knows the times can compute the returns back from them, so a ledger about real prices must not be passed on any more than the prices. A study with 1,000 variants takes about 300 KB.

## The final period

`open_final_period` measures one chosen variant in bars that were kept back. The ledger notes the time before the strategy sees any of them. This is no trial, because nothing is chosen from it. The ledger also knows how often a final period was opened, which bars were used before, and what came out of it. The [verdict](verdict.md) uses all of this, also when the final period is left out later.

## When something goes wrong

| Event | What happens |
|---|---|
| Crash before the entry is finished | SQLite takes the unfinished entry back at the next start. There was no result either |
| Crash after the entry, before the result | the trials stay and count, each as one more chance to be lucky. Another run gives them their result and does not count them twice |
| Crash while a final period is open | it counts as opened, and the variant has shown nothing. If the same variant is asked again, with the same code, settings, signals, costs and bars, the evaluation is finished under the first opening. Nobody has seen a result by then, and the same one comes out. Anything else is another opening |
| Two programs at once | one waits for the other, up to 30 seconds. After that there is an error, no entry and no result |
| Crash while the ledger is started | an empty file stays, and the next `Ledger.new` uses it |
| File missing, damaged, or an entry changed, removed or inserted, also while a program has it open | an error, and no results until it is solved. Put back a copy, or start a new study and say that the older trials were lost |
| Older copy put back | noticed by a program that has the ledger open, but not by one that is started later |
| Ledger with the same name exists | it is opened or refused, never replaced |

Each entry contains the checksum of the one before it, and every use of the ledger checks all of them. A ledger stays with its file if the program changes its folder. Do not put the file on a network drive; SQLite cannot lock it there reliably.

## What it cannot enforce

Python has no closed doors. These ways around the ledger exist:

- private functions, whose names start with an underscore, methods replaced in the class itself, or other software that computes results;
- a new ledger for each attempt, or a ledger that is deleted;
- a file that was written anew with correct checksums, as they contain no secret;
- a `Results` object that somebody filled in by hand;
- variants that were discarded by looking at a chart.

The ledger protects people who want to be honest from forgetting. It is no proof against somebody who wants to cheat.
