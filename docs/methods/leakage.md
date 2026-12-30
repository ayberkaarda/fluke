# Look-ahead detector

A signal at bar *t* may use the bars up to *t* only. If it uses a later one, the result of a backtest is worthless, however careful everything after it is. `fluke check my_strategy.py` and `fluke.honesty.leakage.look_for_leaks` search for this.

**The detector can prove a leak, but never the absence of one.** Its best answer is therefore `nothing-found`.

## How it works

The strategy runs over the whole series. Then the future is changed at 50 places, and the signals of all bars before the place are compared:

| Method | What happens after the last known bar | What only this one finds |
|---|---|---|
| Future taken away | nothing, the series ends | a rule that depends on the length of the series; a rule that remembers a longer series |
| Future replaced | a rise to 7, 49 and 343 times the price; a fall to the same parts; the returns of the series in a random order | a rule that only looks ahead before a large move |

- Half of the places are spread evenly. The others lie directly before the largest falls, rises and volumes.
- The short series come first, the shortest at the beginning. A strategy that remembers earlier calls would otherwise answer from its memory.
- A change of more than 1e-9 is a leak. Smaller ones are taken as rounding, which can depend on the length of a series.
- At the end the whole series runs once more. If the signals differ from the first time, the answer is `unrepeatable`: a random rule without a seed cannot be tested.
- The report names the first bar with a leak and the largest change, the variant, and the bar from which on something was changed. It also says how often the signal changes at all, because a rule that never does anything shows no leak either.
- If a strategy cannot work with a short series, this run is skipped and counted.

No result of the strategy is computed, so the check is no trial and needs no ledger.

## What it cannot find

- **Rare events.** A rule that looks ahead only if something special happens is found only if this happens in one of the tested futures. A rule that waits for a next move between 30.0000 % and 30.0001 % is not found.
- **Knowledge from outside.** A rule that reads the prices from a file or from the internet, or that contains dates of crashes, gives the same signals whatever bars it gets. So does a parameter that was chosen by looking at the whole series; the trial ledger and new data are there for that.
- **Wrong data.** Closing prices that were corrected later, or an index with its members of today, already contain the future.
- **A leak into an unknown time.** The times of all bars stay as they are when the future is replaced. A rule that uses the time of the next bar shows itself only when the future is taken away.
- **Intent.** A strategy that recognises the detector can deceive it.
- **Places between the cuts.** 50 cuts in 1,500 bars leave gaps. A leak that needs the very next bar, in few places only, can lie in one. More cuts help: `--cuts`.

A false alarm is possible, too: a rule that jumps from one side to the other at a threshold, fed by a filter whose rounding depends on the length, can jump because of a rounding difference.

`fluke check` runs the Python file with all rights of the user. There is no sandbox.

## How it is checked

`tests/leaks.py` has 17 strategies that look ahead and 17 that do not. Among the leaks are the next bar, centred means, scaling and ranking over the whole series, filling backwards, a turn before it is confirmed, weekly bars known on Monday, a filter by frequencies, a change of only 0.000001, a rule that behaves well on short series, and one that reacts to moves that do not occur. Among the clean ones are random but seeded signals, a warm-up of 400 bars, recursive filters, filters that round differently for each length, turns that are confirmed later, and models that are fitted anew on the past.

| | Leaks found | False alarms |
|---|---|---|
| Synthetic markets, 4 kinds, 20 seeds each | 1,360 of 1,360 | 0 of 1,360 |
| 10 real series of US industries, last 1,500 days | 160 of 160 | 0 of 160 |

With 1,500 bars and 50 cuts; `studies/leaks.py` repeats it. The seeds of this table were not used before. The two strategies that need volume or highs were left out for the real series, which only have closes.

**These figures say less than they seem to.** The strategies and the detector were written together by the same author, so the set contains what the author thought of. It is no estimate of the share of leaks that would be found in strategies of others.

By hand: without the first method 10 tests fail, without the second one 7.
