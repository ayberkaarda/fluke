# Models

Fluke has models for three questions about a market: how much it will move, in which range the next move will stay, and in which direction it goes. Every model is compared with simple baselines, and the [results](../results.md#models) include the comparisons that it loses.

**Volatility can be forecast in many markets, the direction hardly at all.** A forecast is no recommendation.

```python
from pathlib import Path

from fluke.engine import CostModel
from fluke.honesty.ledger import Ledger
from fluke.models import forecast_direction, forecast_volatility

sizes = forecast_volatility(market, Ledger.new(Path("volatility.ledger")))
costs = CostModel(fee=0.001, spread=0.0005, slippage=0.1)
ways = forecast_direction(market, costs, Ledger.new(Path("direction.ledger")))
```

`fluke forecast volatility` and `fluke forecast direction` do the same from the command line.

## The walk through time

| Setting | Bars | Meaning |
|---|---|---|
| `start` | 1,000 | the first forecast |
| `step` | 250 | the models learn anew after so many bars, from everything before |
| `horizon` | 5 | how far volatility and range look ahead; the direction is always that of the next bar |
| `embargo` | 5 | bars left out in addition to the purged ones |
| `judged_from` | 1,500 | the first bar that counts; the calibration learns from the forecasts before |

A plan whose first model would learn from fewer than 200 bars is refused. If too few of them moved for a direction, there is no opinion.

The label of bar *t* is made of the returns *t* + 1 to *t* + *h*. At the close of bar *t* the labels of the last *h* bars are not known. They are left out, and so are the bars of the embargo.

## Folds, purging and the embargo

The number of trees is chosen with five folds inside the past. **Each fold is tested on bars that come after everything it learned from.** The features remember everything before them, through the exponential average. A bar after the tested block would therefore bring the tested outcomes back as its inputs, however many bars are left out. A test changes the prices of a tested block and checks that nothing changes that was learned from.

For inputs with a short memory there are purged folds, which also learn from what came later. Usual folds are wrong here, because neighbouring labels share returns: whoever learned from bar *t* + 1 knows most of the answer of bar *t*. López de Prado, *Advances in Financial Machine Learning* (2018), chapter 7, describes the remedy:

- **Purging:** a bar is not learned from if its label or its inputs contain a return of the label of a tested bar. How far the inputs look back has to be given.
- **Embargo:** after the last shared return, some more bars are left out, because markets remember more than one label.
- **Checked:** the folds agree with a count by hand of all shared returns, for random settings. In a random walk with labels over 20 bars, shuffled folds report 61.5 % right answers for the direction, and purged ones 50.6 % (six markets, `tests/test_folds.py`). A second test has a chance that drifts slowly: the first bar after a block agrees with the last label of the block in more than 80 % of the cases without an embargo, and in less than 65 % with one of 60 bars.

## Features

13 numbers, all from closing prices up to the bar: the moves over 1, 2, 5, 10, 20, 40 and 60 bars, each divided by the usual size of such a move; the volatility of the last 1, 5, 10, 22 and 66 bars against the exponential average; and this average against all bars so far. They have no unit, so what was learned in calm years can be used in stormy ones.

**No model learns before the [look-ahead detector](leakage.md) has seen the features** in the very market, at 20 places. If it finds anything, there is an error and no forecast. This is a part of the strategy itself, so it also happens if the strategy is given to the engine directly. The tests also send the whole way through the detector: learning, choosing the trees and calibrating.

## Volatility

What is forecast is the mean of the squared returns of the next 5 bars. The volatility is its square root.

| Model | Forecast |
|---|---|
| Always the mean | the mean of all squared returns so far |
| Last value | the mean of the last 5 |
| Exponential average | 0.94 of the average before and 0.06 of the last squared return, as in RiskMetrics (1996) |
| Adapted HAR regression | a regression on the last bar, the last 5 and the last 22. The idea is from Corsi, *A Simple Approximate Long-Memory Model of Realized Volatility*, Journal of Financial Econometrics 7(2), 2009 |
| Boosted trees | LightGBM; Ke and others, *LightGBM: A Highly Efficient Gradient Boosting Decision Tree*, NeurIPS 2017 |

- **Loss:** log *v* + *y* / *v* for the forecast *v* and the outcome *y*. Patton, *Volatility forecast comparison using imperfect volatility proxies*, Journal of Econometrics 160(1), 2011, shows that this loss puts forecasts in the right order although squared returns are a noisy measure of volatility. The trees make the same loss small. It has no unit, and its differences are no per cents.
- **Choice, regression:** this is not the model of Corsi. He uses realised volatility from prices within the day and least squares. Here there are only squared returns, the bars are weighted by the exponential average, and no coefficient can be negative, so that no forecast is. Whether this makes it stronger or weaker was not measured.
- **Choice, trees:** four leaves, a rate of 0.05, at least 100 bars in a leaf. The number of trees is the one with the smallest loss in the five folds. The loss is that of the forecast as it is used, with its unit and its least value. The number can be 0. Then the forecast is the exponential average times one number, and not the mean of the past.
- **Choice, least forecast:** a hundredth of the exponential average, for prices that stand still.

## Range

The range for the move over the next 5 bars reaches equally far to both sides. The question is how many forecast volatilities it needs. The normal distribution has a fixed answer, which is wrong where moves have heavy tails. Here the answer is learned from the outcomes.

- **Start:** the quantile of the first 100 known errors, as in conformal prediction. Its guarantee needs observations whose order does not matter, and a time series has no such property.
- **Steps:** after each outcome that becomes known, the reach grows by 0.02 times the promised level if the range was missed, and shrinks by 0.02 times the rest if it held. Angelopoulos, Candès and Tibshirani, *Conformal PID Control for Time Series Prediction*, NeurIPS 2023, call this quantile tracking.
- **What this guarantees:** let no error be larger than *B* forecast volatilities. Then *T* ranges have at most *B* / 0.02 + 2*h* more misses than promised, whatever the market does. It holds for the ranges as they were given and with outcomes that come *h* bars late. A test tries it with many rows of errors.
- **What it does not:** *B* is not known before. **Over 2,500 bars the bound is too wide to promise anything useful:** with *B* = 5 it allows 260 misses more, which is a tenth of all bars. That the ranges hold 90 % over such a time is measured and not guaranteed. The bound speaks about all bars together, never about calm or stormy times alone.
- **Too wide:** for the lowest level the same bound holds in the other direction. A higher level can hold more than it promises, because it is never smaller than a lower one.
- **Choice:** an outcome is used 5 bars after the forecast and not earlier. A reach can fall below 0. Such a range holds nothing, and without it the guarantee would be wrong in a market that stands still.
- **Levels:** 50, 80, 90 and 95 %. A higher level never has a smaller range.
- **Regimes:** a bar is calm, usual or stormy if its exponential average is in the lower, middle or upper third of the last 500. This is known at the close of the bar.
- **Checked:** a second version in plain loops gives the same numbers.

## Direction

Boosted trees and a logistic regression give a chance that the next close is higher. Baselines are always up, the sign of the last move, and the sign of the exponential average of the moves.

- **Calibration:** what a model calls 60 % need not happen in 60 % of the cases. Fluke looks up the 400 earlier forecasts that are closest to the present one and takes the share of rises after them. Only forecasts count that were made on the walk, before their outcome was known.
- **Abstention:** the share gets a range of 90 % (Wilson, *Probable Inference, the Law of Succession, and Statistical Inference*, 1927). There is an opinion only if the whole range lies on one side of one half. The chance is that of a rise if the price moves at all.
- **The 90 % are a threshold and no error rate.** The range would miss one half in a tenth of the cases if the 400 outcomes were like throws of a coin. Outcomes of a market can depend on each other. If they come in eight blocks of 50 equal ones, a model with nothing to say has an opinion in 73 % of the cases; a test shows it. In the [study](../results.md#models) such a model spoke in about a tenth of the bars, and was right half of the time.
- **In the engine:** each way to answer is a variant of the strategy `Forecasts`, with 1, −1 or 0 as its signal. The signal of bar *t* earns the return from *t* to *t* + 1, after costs. A bar without a move is neither right nor wrong and is left out of the share of right answers. It is not left out of the share of bars with an answer.

## Ledger

All seven ways to answer are written to the [ledger](ledger.md) before one of them has a result, and other settings are other trials. That includes the threshold for an opinion. The five forecasts of volatility are written down before they are compared. They have no result in money, so in the ledger of a strategy each of them would count as a trial without a result and make every verdict stricter. Use a ledger of their own.

Not counted are the numbers of trees that are tried within the past. This choice is a part of the model: it is made anew at every step and never sees a judged bar.

## The same result every time

- All learning uses one thread, because the rounding of a sum over several threads depends on their number. A test compares all forecasts with 1 and 12 threads bit by bit. The deterministic options of LightGBM are set, and the trees are also the same if it is given 12 threads.
- **Models are never stored.** No function reads or writes a model file, because LightGBM 4.7.0 can write outside its memory when it reads a crafted one. A model lives only in the run that trained it.

## How it is checked

- In worlds with a planted answer the models find it, and in worlds without one they do not. The [study](../results.md#models) measures both, next to the best forecast that is possible, which knows the settings of the world.
- By hand: without the purge, without the embargo, without the steps of the ranges, with outcomes that are used too early, or with the raw chance instead of the calibrated one, tests fail.

## A page for one market

`forecast_weeks` in `fluke.models.weeks` gives everything that a page about one synthetic market of weekly bars needs: the ranges at all levels, the results, the opinions, what the ranges held in calm, usual and stormy weeks, and the right answers for each threshold. It learns for 700 weeks before the first week that counts. Every threshold is a trial in the ledger.

The page answers "how far" by a rule, whatever the file says:

| Answer | When |
|---|---|
| yes | over all weeks the ranges of 90 % held 88 to 92 %, no promise over all weeks is 1.96 standard errors or more away, and no kind of week misses 88 to 92 % |
| almost | the ranges of 90 % reach the goal over all weeks, but one of the other two conditions fails. The page names the direction and the clearest miss, or the kinds of weeks |
| less sure than it says, or too careful | over all weeks the ranges of 90 % held less than 88 % or more than 92 % |

The standard error is the one of independent weeks. With four promises, a forecast without any fault gets "almost" more often than once in twenty. That is the side on which the page should err.

## Known weaknesses

- The models see closing prices only. Highs, lows and volumes of real markets contain more about volatility; those of the synthetic markets contain nothing.
- Five squared returns are a noisy outcome. Differences between models look small next to it, and need many bars to show.
- The features contain the moves over 10 and 20 bars. A planted signal with exactly these lengths is easier to find than one of another length.
- Forecasts of different steps come from different models, and the calibration treats them as if they came from one.
- The calibration needs a few hundred bars to notice that a pattern has ended.
- A drift is something to find. In a market that rose for years, a model that learned to say "up" is right more often than half of the time. Compare with always up.
- The trees did not beat the adapted HAR regression in the [study](../results.md#models), and they grow where a mean would be better.
- Around good forecasts the steps do a little more harm than good at 90 %: the ranges are too narrow in calm times and too wide in stormy ones, and score 0.6 to 0.7 % worse than those of the normal distribution.
