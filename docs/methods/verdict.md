# Verdict

The verdict is about one variant: the one with the highest Sharpe ratio after costs among all that were tried. It is either **consistent with luck** or **not explained by luck alone**. The second one is no recommendation and no forecast. It says that the best of so many worthless rules would rarely look like this.

```python
from fluke.honesty.verdict import audit

verdict = audit(market, strategy, costs, ledger, final=market_with_later_bars)
```

`fluke run my_strategy.py` does the same from the command line.

## When there is no verdict

`judge` takes an object of the type `Evidence` and nothing else, and `Evidence` cannot be made from anything that is not fit for a verdict. `audit` then returns a `NoVerdict` with the reason:

| Reason | When |
|---|---|
| not checked for look-ahead | the report of the [detector](leakage.md) belongs to another strategy, other settings or another market. It is tied to them by three checksums: of the code with its settings, of the prices, and of all signals |
| cannot be checked for look-ahead | the signals came as numbers without their rule |
| uses bars that were not known yet | the detector found it, or signals changed when the final bars were added |
| gives other signals each time | |
| without costs | fee, spread and slippage are all 0 |
| trials are missing in the ledger | |
| too few bars | fewer than 500 returns. The error rates were not measured for less |
| no variant ever had a result | |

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

**Trials that are not shown.** The tests see the returns of the strategy that is audited. The ledger may have more trials, from other rules or other markets. They count as well: the number of independent trials is scaled up in proportion, their spread is taken to be at least the one of pure luck, and the p-value of the reality check is multiplied by all trials / trials shown. This is the correction of Bonferroni with weights, and it is valid whatever the other trials were.

**Final period.** It continues the prices of the search and is opened only if everything before allows a verdict. The ledger notes the time before anything is computed. If the study has opened a final period before, the verdict says so, and the p-value is multiplied by the number of openings. That is a rough correction: whoever changes a rule after looking at the result has used up the data.

## What it does not know

- Trials that never got into the ledger, and ideas that came from looking at a chart of the same prices.
- Whether the past resembles the future.
- Costs that were stated too low. Trying several costs is not counted as trials.
- A leak that the detector [cannot find](leakage.md#what-it-cannot-find).
- Whether a rule does more than to be long in a rising market. Compare with buy-and-hold; synthetic markets have no trend, real ones do.
