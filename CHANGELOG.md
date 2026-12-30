# Changes

Versions follow [Semantic Versioning](https://semver.org). The versions of the report, the forecast and the ledger are counted on their own.

## 1.0.0

The first release.

- Synthetic markets whose true answer is known, prices of your own from a CSV file, and daily returns of US industries for local use.
- An engine with fees, spread and slippage, in Python and again in the browser. [Common files](docs/methods/browser-engine.md) compare the two.
- A ledger that counts every variant before its result is known, a detector for rules that use later bars, and a verdict that rests on both.
- `fluke run --report` and `fluke report`: a verdict as a file with a version, without any price.
- Forecasts of volatility, of a range, and of a direction that may answer "no opinion", each next to simple baselines. The boosted trees did not beat the simple regression.
- The lab, a page in English and Turkish that computes everything in the browser.
- Published studies with their designs and seeds: how often the verdict is wrong, what the detector finds, what the models are worth, and well-known rules on real returns. `fluke study` runs them again.
- `fluke race`: 1,000 rules that toss a coin, and what becomes of the winner.

Known limits are in the [README](README.md#known-limitations). The most important one: weak edges are called luck.
