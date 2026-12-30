# Look-ahead detector

A signal at bar *t* may use the bars up to *t* only. If it uses a later one, the result of a backtest is worthless, however careful everything after it is. `fluke check my_strategy.py` and `fluke.honesty.leakage.look_for_leaks` search for this.

**The detector shows that signals depend on later bars. It never shows that they do not.** Its best answer is therefore `nothing-found`. A dependence is nearly always a look-ahead, but not always one that earns anything: [rounding at a tie](#false-alarms) is the exception.

## How it works

The strategy runs over the whole series. Then the future is changed at 100 places, and the signals of all bars before the place are compared:

| Method | What happens after the last known bar | What only this one finds |
|---|---|---|
| Future taken away | nothing, the series ends | a rule that depends on the length of the series |
| Future replaced | a rise to 7, 49 and 343 times the price and then the usual moves; a fall to the same parts; the returns of the series in a random order | a rule that only looks ahead before a large move |

- Half of the places are drawn at random, one in each of equal sections of the series, because equal steps can miss a rule that does something every 50 bars each time. The others lie directly before and directly after the largest falls, rises and volumes. The first two bars are always among them.
- **Every run gets a strategy that has seen nothing before**, like the one in a backtest. `fluke check` loads the file anew each time. `look_for_leaks` copies the strategy; pass `fresh=lambda: load_strategy(file)` if its module remembers something, as a copy does not reset that.
- The strategy is asked for as many variants at once as in a backtest.
- A change of more than a billionth of the largest position of the variant is a leak. Smaller ones are taken as rounding, which can depend on the length of a series. The size of the positions is taken into account because the Sharpe ratio does not depend on it.
- The whole series runs three times. If the signals differ, the variant is `unrepeatable`: a random rule without a seed cannot be tested. A suspected variant runs ten times more, because dice can agree by chance. Other variants of the same family are judged all the same.
- A run in which the strategy fails, or gives something that is no signal, shows nothing. It is counted, and the first error is printed. If fewer than half of the runs of one method work, the answer is `uncheckable`.
- The report names the first bar with a leak and the largest change, the variant, and the bar from which on something was changed. It also says how often the signal changes at all, because a rule that never does anything shows no leak either.

No result of the strategy is computed, so the check is no trial and needs no ledger.

Without `--market`, `fluke check` uses three synthetic markets: two with daily bars, and one with seven bars a day, missing hours and holes in the volume. If a rule does not work with holes, it gets the last one without them, and this is said. **A rule that needs something else cannot show its leak there**, for example minutes, holes in the prices, or prices of another market. Give it a market that has these.

## What it cannot find

- **Rare events.** A rule that looks ahead only if something special happens is found only if this happens in one of the tested futures. A rule that waits for a next move between 30.0000 % and 30.0001 % is not found.
- **Knowledge from outside.** A rule that reads the prices from a file or from the internet, or that contains dates of crashes, gives the same signals whatever bars it gets. So does a parameter that was chosen by looking at the whole series; the trial ledger and new data are there for that.
- **Wrong data.** Closing prices that were corrected later, or an index with its members of today, already contain the future.
- **A leak into an unknown time.** The times of all bars stay as they are when the future is replaced. A rule that uses the time of the next bar shows itself only when the future is taken away.
- **Intent.** A strategy that recognises the detector can deceive it.
- **Places between the cuts.** 100 cuts in 1,500 bars leave gaps. A leak that needs the very next bar, in few places only, can lie in one. More cuts help: `--cuts`.
- **Dice with one face.** A rule that gives another answer only once in a hundred calls can look repeatable.

## False alarms

Sums are rounded, and the rounding can depend on the length of a series. If a value lies exactly at the threshold of a rule, for example a share of rising days of exactly one half, the last digit decides, and the signal jumps from one side to the other. This is a dependence on later bars in the literal sense, but nothing can be gained from it.

**The detector cannot tell the two apart**, because the same thing happens in both: other later bars, another signal. Small changes of the known prices do not help either, as such a share stays exactly one half. So it reports a leak and does not weaken the check. The way to find out is to round the value before the comparison, `np.round(value, 9) > 0.5`, and to check again. A tie is then gone, and a rule that looks ahead is still found. `fluke check` says so with every leak.

`fluke check` runs the Python file with all rights of the user. There is no sandbox.

## How it is checked

### Strategies written with the detector

`tests/leaks.py` has 21 strategies that look ahead and 20 that do not. Among the leaks are the next bar, centred means, scaling and ranking over the whole series, filling backwards, a turn before it is confirmed, weekly bars known on Monday, a filter by frequencies, positions of a billionth, a leak at the first bar only, a table that the first call fills, and one that reacts to moves that do not occur. Among the clean ones are random but seeded signals, a warm-up of 400 bars, recursive filters, filters that round differently for each length, turns that are confirmed later, models that are fitted anew on the past, and one that refuses a window with rises only.

| | Leaks found | False alarms |
|---|---|---|
| Synthetic markets, 4 kinds, 20 seeds each | 1,680 of 1,680 | 0 of 1,600 |
| Hourly market with holes, 20 seeds | 420 of 420 | 0 of 400 |
| 12 real series of US industries, last 1,500 days | 240 of 240 | 0 of 216 |

With 1,500 bars and 100 cuts; `studies/leaks.py` repeats it. The seeds of this table were not used before. Strategies that need volume or highs were left out for the real series, which only have closes.

**These figures say less than they seem to.** The strategies and the detector were written together by the same author, so the set contains what the author thought of. It is no estimate of the share of leaks that would be found in strategies of others.

### Blind test

90 other strategies, 51 leaking and 39 clean, were written and frozen with the expected answer before their author opened the detector, its tests or this page. They met the detector as it was at commit `45d02de`, **before the changes that this test led to**:

| `fluke check` without a market, commit `45d02de` | Rate | 95 % interval (exact) |
|---|---|---|
| Ordinary leaks found | 42 of 46 = **91.3 %** | 79.2 to 97.6 % |
| The same with 5 special ones (memories, dates picked by hand) | 45 of 51 = **88.2 %** | 76.1 to 95.6 % |
| False alarms among clean strategies that could be checked | 2 of 37 = **5.4 %** | 0.7 to 18.2 % |
| Clean strategies that could not be checked at all | 1 of 38 | 0.1 to 13.8 % |

On five further markets, 213 of 217 pairs of ordinary leak and market were found. One strategy with random signals was rightly called `unrepeatable` and is in no rate.

- The mix of strategies was chosen and not drawn from real ones, so the intervals cover the size of the sample and nothing else. The author had not read the code, but is not a random user either.
- Three of the four ordinary misses need hourly bars or holes, which the standard markets did not have. The others were a rule that looks one bar further after a jump, a table filled by the first call, and dates picked by hand. Both false alarms were rounding at a tie. The strategy that could not be checked failed with an invented future, which ended the whole check.

After the changes the same 90 strategies ran again. **These figures are not blind any more**, as the changes were made with the misses in view:

| The same strategies after the changes | Rate |
|---|---|
| Ordinary leaks found | 46 of 46 |
| The same with the 5 special ones | 50 of 51; the dates picked by hand cannot be found |
| False alarms | 2 of 38, both rounding at a tie |

They show that the known gaps are closed, and nothing about unknown ones. The first rerun also showed a gap that the changes had opened: evenly spaced places missed a rule that is fitted anew every 50 bars. Since then the places are drawn at random.

A second blind test, with new strategies that were written after the changes, has not been made yet.

<!-- Second blind test: commit, number of strategies, the same table as above. -->
