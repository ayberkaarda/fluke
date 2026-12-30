# Statistics

Which formulas Fluke uses, where they come from, and which reading was taken where a source leaves a choice. How they lead to a verdict is in [verdict](verdict.md).

All Sharpe ratios in the formulas are per bar: mean of the returns divided by their standard deviation, with the divisor *n* − 1 for the variance. They are only shown per year. *n* is the number of returns.

## How certain one Sharpe ratio is

Bailey and López de Prado, *The Sharpe Ratio Efficient Frontier*, Journal of Risk 15(2), 2012, equations 8 to 11 ([text](https://www.davidhbailey.com/dhbpapers/sharpe-frontier.pdf)). The standard error of an estimated ratio *S* is

&nbsp;&nbsp;&nbsp;&nbsp;√( (1 − *γ*₃*S* + (*γ*₄ − 1)/4 · *S*²) / (*n* − 1) )

with skewness *γ*₃ and kurtosis *γ*₄, which is 3 for a normal distribution. The probabilistic Sharpe ratio is the normal probability that the true ratio is above a threshold.

- **Choice:** the paper does not say with which divisor the skewness and the kurtosis are estimated. Fluke uses *n*, the plain moments. For 500 bars and more this makes no difference that matters.
- **Checked:** the example of section 3 of the paper gives 0.982 and 0.913 for 24 months, and 0.953 for 36 months. Fluke gives the same. The paper prints its ratio with three digits only, which moves the last value by up to 0.0004.
- **Weakness:** it is a formula for long series. It assumes that the returns have a fourth moment, and that they do not depend on each other in their mean.

## What the best of many shows by luck

Bailey and López de Prado, *The Deflated Sharpe Ratio*, Journal of Portfolio Management 40(5), 2014, equations 1 and 2 ([text](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf)). The best of *N* independent trials without skill has an expected ratio of about

&nbsp;&nbsp;&nbsp;&nbsp;*S*₀ = √*V* · ( (1 − *γ*) · *Z*⁻¹(1 − 1/*N*) + *γ* · *Z*⁻¹(1 − 1/(*N*e)) )

where *V* is the variance of the ratios of the trials, *γ* = 0.5772… and *Z* the normal distribution. The deflated Sharpe ratio is the probabilistic one with the threshold *S*₀.

- **Checked:** the numerical example of the paper gives *S*₀ = 0.1132 and 0.9004 for 100 trials, 0.9505 for 46 trials, and 0.9505 for 88 trials with normal returns. Fluke gives the same digits.
- **Choice:** the formula is for many trials. With one trial it is minus infinity, and just above one it is negative. Fluke uses 0 in these cases.
- **Weakness, strict:** the paper compares the best ratio with its *expected* value under luck and then allows the uncertainty of a *single* ratio. But the best of many varies less than a single one. So with many independent trials the deflated ratio exceeds 0.95 much more rarely than in 5 % of the cases, and it misses real edges that other tests find.
- **Weakness, own skill counts as luck:** *V* is measured from the trials. If some of them have a real edge, *V* and with it the threshold grows.

## How many independent trials there were

The same paper, appendix A.3, equations 8 and 9: with *M* trials and the average correlation *ρ* of their returns, *N* = *ρ* + (1 − *ρ*)*M*.

- **Choice:** the average correlation can be slightly negative. Then the formula gives more trials than there were. Fluke never uses more than *M* or less than 1.
- **Weakness:** the paper calls this an interpolation between two extremes. For trials in a few tight groups it gives far too many independent ones: two groups of 500 copies each, unrelated to each other, count as about 500 and not as 2. The error is on the strict side.

## Reality check

White, *A Reality Check for Data Snooping*, Econometrica 68(5), 2000, section 3 ([text](https://www.ssc.wisc.edu/~bhansen/718/White2000.pdf)): resample the returns of all variants at the same bars, subtract from each its own mean, so that all are worth nothing, and see how often the best of them is as good as the best that was observed. This keeps the dependence between the variants, and nothing has to be estimated about their number.

- **Choice, scaled:** White compares mean returns. Fluke compares Sharpe ratios, in the sample and in every resample, because the best variant is chosen by its Sharpe ratio, and because variants that hold larger positions would otherwise decide alone. This is the first step of the studentised method of Romano and Wolf, *Stepwise Multiple Testing as Formalized Data Snooping*, Econometrica 73(4), 2005, equation 11 ([text](https://econ-papers.upf.edu/papers/712.pdf)), who give the reasons in section 4.2.
- **Choice, blocks:** the stationary bootstrap of Politis and Romano, as in White's paper, with a mean length of *n*^(1/3): 14 bars for 2,500. The theory asks for a length that grows at this rate and leaves the factor open.
- **Choice, p-value:** (1 + number of resamples that are as good) / (1 + number of resamples), with 2,000 resamples. White has no 1 in it; with it the value is never 0, and the test does not reject too often because of few resamples.
- **Checked:** White's examples use data that are not in the paper, so they cannot be repeated. Instead, for 50 independent variants the p-value agrees with the exact one, 1 − *Z*(*t*)^50, and a second version with plain loops gives the same number.
- **Weakness:** variants that lose are treated as if they were worth nothing. This makes the test strict if there are many of them. Hansen (2005) has a correction for it that is not used here.

## Probability of overfitting

Bailey, Borwein, López de Prado and Zhu, *The Probability of Backtest Overfitting*, Journal of Computational Finance 20(4), 2017, algorithm 2.3 ([text](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf)). The time is cut into 16 blocks. For each choice of 8 of them, the best variant of these 8 is ranked among all variants in the other 8. The result is the share of the choices in which it is not above the median.

- **Error in the paper:** it says twice that 16 blocks have 12,780 combinations. There are 12,870.
- **Error in the paper:** step 4c calls *J* "the testing set", but in 4a it is the training set. Fluke follows 4a, which is the only reading that fits the rest.
- **Choice:** bars that do not fill a block are dropped at the start. Variants with the same ratio share the mean of their ranks. A variant that did nothing in a half has the ratio 0. The performance is measured by the Sharpe ratio.
- **Choice:** with fewer than 10 variants there is no value. The paper asks for many more than 10.
- **Checked:** the examples of the paper use random data without a seed. A table of 4 blocks and 3 variants is worked out by hand instead, and a second version with plain loops gives the same values.
- **Weakness:** it says whether the *choice* of the best variant carries over, not whether the variant is any good. If all variants are equally good, it is high; the paper says so in section 5.2. In worlds without any edge it varies widely from one market to the next. So it is shown and does not decide.
