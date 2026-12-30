# Verdict

The verdict is about one variant: the one with the highest Sharpe ratio after costs among all that were tried. It is either **consistent with luck** or **not explained by luck alone**. The second one is no recommendation and no forecast. It says that the best of so many worthless rules would rarely look like this.

```python
from fluke.honesty.verdict import audit

verdict = audit(market, strategy, costs, ledger, final=market_with_later_bars)
```

`fluke run my_strategy.py` does the same from the command line.

## The report

`fluke run --report report.json` writes the same verdict to a new file, and `fluke report report.json` shows it in words. The file has a [version and a fixed shape](../../src/fluke/report.py). It holds the verdict, the name and the length of the market, the seed, the commit, and the machine with its versions.

- Where there is no verdict, the report has none either. It says why.
- It has no price, no return and no list of numbers. If a strategy fails, its own message is left out, because it could contain some.
- It says when the final period was opened, how many were opened before, and how many of the bars were known already.
- `run` takes the place of the file before it opens the final period, and fills it in one step at the end. It refuses a file that is there already and one that is also the ledger, so an unwelcome report cannot be replaced by accident.
- `fluke report` refuses a file whose parts do not fit together: probabilities outside of 0 to 1, a conclusion that does not follow from the methods, or steps that do not follow from each other. It makes the sentences anew from the numbers and does not repeat the ones in the file. That finds mistakes. The file is not signed, so it proves nothing about where the numbers come from; repeating the run does.

`report` does not run the strategy again. A second run would open the final period a second time.

## When there is no verdict

`judge` takes an object of the type `Evidence` and nothing else, and `Evidence` cannot be made from anything that is not fit for a verdict. `audit` then returns a `NoVerdict` with the reason:

| Reason | When |
|---|---|
| not checked for look-ahead | the report of the [detector](leakage.md) belongs to another strategy, other settings or another market. It is tied to them by three checksums: of the code with its settings, of the prices, and of all signals |
| cannot be checked for look-ahead | the signals came as numbers without their rule, or the rule failed too often with fewer bars |
| uses bars that were not known yet | the detector found it |
| gives other signals each time | |
| without costs | fee, spread and slippage are all 0, or the best variant paid nothing. Slippage follows the last moves, and at the first bar there are none |
| trials are missing in the ledger | the ledger does not have these variants, or another ledger wrote the results down |
| too few bars | fewer than 500 returns. The error rates were not measured for less |
| there is no result that could be judged | the returns are constant, with costs or without |

As everywhere in Python, this holds for the public functions. Whoever fills in a `Results` object by hand gets around it.

## The steps

The corrections are always applied in this order, because the order changes how much each of them seems to take away. Every step has the annual Sharpe ratio of the chosen variant before and after it, with an interval of 90 %.

| Step | Before | After |
|---|---|---|
| 1. Look-ahead | as claimed, without costs | the same, if no leak was found. If there is one, the signals are computed anew at every bar with the bars up to it, and there is no verdict |
| 2. Costs | without costs | with costs |
| 3. Number of trials | with costs | less what the best of all trials shows by luck, *S*₀ |
| 4. New data | after step 3 | what the variant reached in the final period, which was not used before |

Look-ahead comes first because everything after it means nothing with a leak. Costs come before the trials because the variants are chosen by their result after costs. New data come last because they can be used only once. If the trials came before the costs, the share of the trials would be computed from other numbers and would be different.

The intervals say how certain a single ratio is. They do not know that the variant was selected; that is what step 3 is for. The ratio after step 3 is no estimate of the true ratio. It is the part that luck does not explain on average.

## The conclusion

| Method | Speaks against luck if | Decides |
|---|---|---|
| [Reality check](statistics.md#reality-check) | p ≤ 0.05 | yes |
| [Deflated Sharpe ratio](statistics.md#what-the-best-of-many-shows-by-luck) | 1 − ratio ≤ 0.05 | yes |
| [Probability of overfitting](statistics.md#probability-of-overfitting) | ≤ 0.05 | no |
| New data, if they were opened | p ≤ 0.05 for the final period alone | yes |

"Not explained by luck alone" needs all methods that decide. If some of all methods speak against luck and others do not, `disagreement` is true, and the verdict lists what each one said. This rule was fixed before the [error rates](../results.md) were measured. It is strict: a real edge that is weak or was seen for a short time is called consistent with luck, and that is no proof that there is none.

**Trials that are not shown.** Whoever hands in only the best variant gains nothing. The ledger keeps for every variant the sums of its returns in 64 groups of neighbouring bars, and the reality check compares with all of them. The deflated ratio counts them as well. See the [statistics](statistics.md#reality-check).

**Final period.** It continues the prices of the search with 100 to 20,000 new bars, and it is opened only if everything before allows a verdict.

1. The ledger notes the opening before the strategy sees any of the new bars.
2. The strategy never gets them all. It is asked at each bar anew, with the bars up to this one, so it cannot look ahead there.
3. The ledger keeps the p-value. A later verdict on the same variant without the final period uses it again. If another variant is judged after an opening, it has shown nothing in new bars, and the verdict is "consistent with luck" until it has.
4. Bars are new only if the study has not used them before. Fluke recognises them by their times and returns, whatever the file is called and wherever it starts. If more than 1 % of them were used in a search or in an earlier final period, they say nothing: what the variant had shown before still counts, or else 1.
5. If the study opened other periods before, the p-value is multiplied by the number of openings. That is a rough correction for a study that collects new data until it likes them.

## What it does not know

- Trials that never got into the ledger, and ideas that came from looking at a chart of the same prices.
- Whether final bars were seen outside of this study: in another ledger, in a chart, or with bars of another length. Prices that were rounded in another way, or a series with other times, are not recognised either.
- Whether the past resembles the future.
- Dependence that lasts for a large part of the series. The [results](../results.md#returns-that-depend-on-each-other) show from where on.
- Costs that were stated too low. Trying several costs is not counted as trials.
- A leak that the detector [cannot find](leakage.md#what-it-cannot-find).
- Whether a rule does more than to be long in a rising market. Compare with buy-and-hold; synthetic markets have no trend, real ones do.
