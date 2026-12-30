<div align="center">

# Fluke

**Is a trading strategy skill or luck? Fluke counts every variant you tried, looks for rules that see the future, charges the costs, and then says "consistent with luck" or "not explained by luck alone".**

English | [Türkçe](README.tr.md)

[![CI](https://github.com/ayberkaarda/fluke/actions/workflows/ci.yml/badge.svg)](https://github.com/ayberkaarda/fluke/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**[Open the lab](https://ayberkaarda.github.io/fluke/)**: it runs in your browser, and a file with your own prices never leaves it.

<img src="docs/screenshots/en/01-race.png" alt="The race in the lab: 1,000 dots, each a rule that tosses a coin, piled up by their result over three years. The winner, no. 668, made +136%. A line leads from it to its result on new data, -11% and place 560" width="900">

</div>

1,000 rules toss a coin, and one looks like a genius. On new data it falls to place 560. The example was picked from about 60 made-up markets because the fall is easy to see; *Try another market* shows one that nobody picked.

> **This is not investment advice.** Fluke is a tool for learning statistics. A verdict against luck is no forecast, and "consistent with luck" does not prove that there is nothing.

**What was measured**, on made-up markets whose true answer is known, misses included. The brackets are 95 % intervals.

| Question | Measured |
|---|---|
| How often does the verdict speak against luck when there is only luck? | 2.1 % with 10 trials (2.0 to 2.3), 1.4 % with 100, 0.7 % with 1,000; the target was at most 5 % |
| And if nobody counts the trials? | 25.0 % with 10 trials, 68.6 % with 1,000 |
| How often is a real edge found? | **Weak edges are missed.** Ten years of daily returns, 10 trials: 14.3 % for a true Sharpe ratio of 1, and 93.9 % for a ratio of 2 |
| Does the detector find rules that look ahead? | 60 of 62 written by another author, no false alarm among 59 clean ones. **The two misses are gaps that are still open** |
| Do boosted trees forecast volatility better than a simple regression? | **Never.** They were worse in three of four kinds of markets, and no difference was shown in the fourth |
| Do ranges of 90 % hold 90 %? | 90.0 % over all bars, but only **84.6 %** in the true storms of one kind of market |

All tables, with their designs and seeds, are in [the results](docs/results.md).

**Worth a look:**

- **The trial is written down first.** `backtest` has no way around the ledger: the entry is on the disk before the first result exists. So the number of tries does not depend on what anybody remembers ([ledger](docs/methods/ledger.md)).
- **No verdict without the checks.** Without costs, without a look-ahead check or with trials missing in the ledger there is a reason instead of a verdict, and the type checker sees it too ([verdict](docs/methods/verdict.md)).
- **The future is changed, and the past has to stay.** The detector replaces everything after 100 places and compares the old signals. It can prove that a rule looks ahead, and never that it does not ([detector](docs/methods/leakage.md)).
- **Tested by somebody else.** The strategies written with the detector were all found, which says little. So another author wrote 90 more without seeing the code: 42 of 46 ordinary leaks were found, with 2 false alarms among 37 clean ones. After the fixes, a new set of 133 gave the figures above, and the detector was not changed because of it ([blind tests](docs/methods/leakage.md#blind-test)).
- **Two studies were replaced.** Reviews found mistakes in the first study of the error rates and in the first one of the models. The code was corrected and both were run again with new seeds and a design that was committed first. The old figures stand next to the new ones or are named there ([models](docs/results.md#models), [error rates](docs/results.md#how-often-the-verdict-is-wrong)).
- **Two engines that have to agree.** Python with Numba runs the studies, TypeScript runs in the page. Signals, returns and p-values of the reality check are the same to the last bit, the rest within 1e-11 ([how they are compared](docs/methods/browser-engine.md#how-the-two-engines-are-compared)).

## Features

- **Markets with a known answer.** Four kinds of weather, from a random walk to calm and stormy times, with or without a planted signal whose Sharpe ratio is stated ([markets](docs/methods/markets.md)).
- **Your own prices** from a CSV file. Repeated lines, gaps and jumps are listed, nothing is filled in, and two prices for one day are an error with the number of the line.
- **An engine** that holds a signal from the next bar on, always, and charges fee, spread and slippage. There is no option that turns the shift off ([ADR-0001](docs/adr/0001-position-on-the-next-bar.md)).
- **A trial ledger** in one file, with a chain of checksums. It also knows which bars were used as a final test before.
- **Four corrections in a fixed order:** look-ahead, costs, number of trials, new data. Each one shows the result before and after.
- **Two tests that decide,** White's reality check and the deflated Sharpe ratio, and one that is only shown, the probability of overfitting. If they disagree, the verdict says so ([statistics](docs/methods/statistics.md)).
- **Forecasts that know their limits.** Volatility, a range for the next move, and a direction that may answer "no opinion", each next to simple baselines ([models](docs/methods/models.md)).
- **A lab in the browser** with six places: one rule, the race, a builder, a guessing game, a forecast, and your own prices. English and Turkish, for keyboard and mouse, checked with axe in the browser tests.

Not in this version: several instruments in one backtest, bars below one hour, live prices, orders, and any recommendation.

## Architecture

```mermaid
flowchart TB
  subgraph Python["Python package, src/fluke"]
    DATA["Markets<br/>data"]
    RULE["Strategies<br/>strategies"]
    LEDGER[("Trial ledger<br/>honesty/ledger")]
    ENGINE["Engine with costs<br/>engine"]
    LEAK["Look-ahead detector<br/>honesty/leakage"]
    STATS["Reality check,<br/>deflated Sharpe ratio<br/>honesty"]
    VERDICT["Verdict or a reason<br/>honesty/verdict"]
    MODELS["Forecasts<br/>models"]
  end
  STUDIES["Studies<br/>studies"]
  GOLDEN[("Golden vectors<br/>golden")]
  LAB["Lab in the browser<br/>lab"]

  DATA --> LEAK
  RULE --> LEAK
  RULE --> ENGINE
  DATA --> ENGINE
  ENGINE -- "trials, before the results" --> LEDGER
  LEDGER -- "all trials" --> STATS
  ENGINE --> STATS
  LEAK --> VERDICT
  STATS --> VERDICT
  MODELS -- "as a strategy" --> ENGINE
  VERDICT -- "asked thousands of times" --> STUDIES
  VERDICT -- "answers" --> GOLDEN
  GOLDEN -- "have to be the same" --> LAB
```

**What happens to a strategy**

```mermaid
sequenceDiagram
  participant Y as You
  participant D as Detector
  participant L as Ledger
  participant E as Engine
  participant V as Verdict
  Y->>D: strategy and prices
  D->>D: change the future at 100 places
  D-->>V: leak, or nothing found
  Y->>E: the same strategy, with costs
  E->>L: every variant
  L-->>E: written
  E-->>L: results
  L-->>V: all trials of the study
  V->>V: look-ahead, costs, trials
  opt a final period is given and a verdict is possible
    V->>L: opened, once
    V->>E: new bars, one by one
  end
  V-->>Y: consistent with luck, not explained by luck alone, or no verdict and why
```

The lab has the same parts in TypeScript, in a worker, so the page stays free while they compute ([browser engine](docs/methods/browser-engine.md)).

## Screenshots

Taken from the built lab with the real engine, in a browser without a window. All markets are made up.

### One rule

A rule makes +155% in three years, and none of 1,000 markets of pure luck did better. This market was picked from about 1,000 because it shows the four corrections well.

![A rising curve that ends at +155%, a closed area for new data, and below it 1,000 dots of luck that all stay under this result](docs/screenshots/en/02-one-rule.png)

### Look-ahead

The first correction. On day 94 the rule said "up". Without the prices after that day it says "down", so it had used them.

![Two rows of triangles for the days 83 to 94. With all prices the last one points up, with prices that end on day 94 it points down](docs/screenshots/en/03-look-ahead.png)

### Number of tries

The same rule without the future and with costs: +32%. It was the best of 84 settings, and with 84 settings luck does better in 509 of 1,000 markets.

![The curve that is left ends at +32%, inside the white area of luck. Below it, half of the 1,000 dots lie above the rule](docs/screenshots/en/04-tries.png)

### The other verdict

A signal was hidden in this market, and the rule found it. The example was picked from 60 such markets because it holds up; many do not.

![Verdict not explained by luck alone, with three p-values, a curve above the area of luck in old and new data, and 4 of 1,000 dots above the rule](docs/screenshots/en/05-skill.png)

### Skill or luck?

Five markets, one question. Then the answer comes, with the numbers that decide.

![The game after a wrong guess: the answer is luck, the rule was the best of 200 coin tosses, and luck did better in 176 of 1,000 markets](docs/screenshots/en/06-guess.png)

### Build your own rule

Every setting counts as a try, also the ones you throw away. Nobody picked this market.

![The builder with 21 counted tries, the verdict consistent with luck, and what luck gets with as many settings](docs/screenshots/en/07-build.png)

### Your own prices

The file is read in the browser and sent nowhere. The last part stays closed until you open it, once. The file in the picture is made up.

![A CSV file with 2,500 days is ready, with a repeated line and a jump listed, and the last 1,000 days closed](docs/screenshots/en/08-prices.png)

### Forecast

One made-up market of weekly bars, whose seed was fixed before anything was seen. The ranges held a little less often than promised: 882 of 1,000 weeks instead of 900, and 927 instead of 950. For the direction the model is no better than always saying "up": forced to answer every week it was right 512 times, and "up" was right 516 times. It had an opinion in 258 weeks, and 138 of them were right.

![The forecast page says: how far, almost; which way, no clear advantage over a coin. Below, the ranges with what happened, and what they held in calm, usual and stormy weeks](docs/screenshots/en/13-forecast.png)

### The race as lines

The same race as at the top, day by day.

![1,000 lines that spread out over three years. The winner leaves them behind and falls back among them in the new data](docs/screenshots/en/09-race-paths.png)

### On a small screen

<p>
<img src="docs/screenshots/en/10-phone-rule.png" alt="One rule at the width of a phone: all four corrections in one column, from +155% to -4% on new data" width="270" align="top">
<img src="docs/screenshots/en/11-phone-race.png" alt="The race at the width of a phone" width="270" align="top">
<img src="docs/screenshots/en/12-phone-build.png" alt="The builder at the width of a phone, with its verdict" width="270" align="top">
</p>

## The command line

A real session. The first rule is long while the price is below its average and short above it. The average is that of the whole series, so the rule knows prices that come later.

```python
# cheap.py
import numpy as np


def signal(bars):
    return np.where(bars.close < bars.close.mean(), 1.0, -1.0)
```

```python
# my_strategy.py
from fluke.strategies import Momentum

strategy = Momentum(lookbacks=(5, 10, 20, 40, 60, 120))
```

```console
$ uv run fluke data synthetic --weather clusters --signal momentum --sharpe 1.5 --folder .
synthetic-clusters-0-c679b6d0: 2520 bars from 2000-01-03 to 2009-08-28
  kept as synthetic-clusters-0-c679b6d0.parquet

$ uv run fluke check cheap.py --market synthetic-clusters-0-c679b6d0.parquet
synthetic-clusters-0-c679b6d0: leak
  1 variants over 2520 bars, 411 runs, 25 changes of the signal
  first: the signal of variant 0 at bar 0 changes by 2 with the bars from 491 on (future taken away)
  largest: the signal of variant 0 at bar 0 changes by 2 with the bars from 491 on (future taken away)
  If a value of the rule lies exactly at its threshold, rounding alone can do this. Round the
  value to 9 digits before the comparison and check again: a rule that really looks ahead
  still does

$ uv run fluke run my_strategy.py --market synthetic-clusters-0-c679b6d0.parquet \
    --ledger study.ledger --fee 0.001 --spread 0.0005 --slippage 0.1 --report report.json
Verdict: consistent with luck
  variant 2 of momentum, 2519 returns, 6 trials in the study
Annual Sharpe ratio, with an interval of 90 % that ignores the selection:
  look-ahead: 1.31 (0.78 to 1.83) -> 1.31 (0.78 to 1.83)
    No use of later bars was found, so nothing is taken off. That is no proof.
  costs: 1.31 (0.78 to 1.83) -> 0.74 (0.17 to 1.31)
    Fees, spread and slippage change the Sharpe ratio by -0.57.
  number of trials: 0.74 (0.17 to 1.31) -> 0.00 (-0.57 to 0.57)
    The best of 6 trials, worth 3.7 independent ones, shows a Sharpe ratio of about 0.74 by luck alone.
Methods, where at most 0.05 speaks against luck:
  reality check: 0.097
  deflated Sharpe ratio: 0.497
```

**This verdict misses something.** The market has a planted signal over 20 bars with a Sharpe ratio of 1.5, and variant 2 is exactly the rule that follows it. The costs take almost half of it, and the rest is no more than luck shows here. That is the price of few wrong verdicts.

| Command | What it does |
|---|---|
| `fluke data synthetic`, `csv`, `french`, `show` | makes, checks or fetches prices, and says what is known about them |
| `fluke check FILE` | looks for signals that use the future |
| `fluke run FILE` | tests all variants and gives a verdict; `--final` adds new bars, which are new only once |
| `fluke report FILE` | shows a verdict that `run --report` kept, without running anything again |
| `fluke race` | 1,000 coin tosses, the best one, and its place in new data |
| `fluke forecast volatility`, `direction` | compares the models with the baselines |
| `fluke study` | lists the published studies and runs one of them again |
| `fluke bench` | measures the speed of the engine |

## Tech stack

| Component | Path | Stack |
|---|---|---|
| Package and command line | [`src/fluke`](src/fluke) | Python 3.13, NumPy, Numba, SciPy, PyArrow, Pydantic, Typer |
| Models | [`src/fluke/models`](src/fluke/models) | scikit-learn, LightGBM |
| Studies | [`studies`](studies) | Python and Polars; designs as TOML, results as JSON |
| Lab | [`lab`](lab) | TypeScript, React, Vite, Tailwind CSS, Comlink, Zod; the charts are drawn on canvas |
| Tests | [`tests`](tests), [`lab/e2e`](lab/e2e) | pytest, Hypothesis, mypy, Ruff, Vitest, Playwright, axe |

All versions are pinned and listed in [docs/versions.md](docs/versions.md).

## Quick start

**Look at it.** [Open the lab](https://ayberkaarda.github.io/fluke/) and press *Show the truth*.

**Use it.** Needed: [uv](https://docs.astral.sh/uv/) 0.13.9, which also brings Python.

```sh
git clone https://github.com/ayberkaarda/fluke.git
cd fluke
uv sync --locked
uv run fluke race
```

Then follow the session above. A strategy is a Python file with a function `signal(bars)` that returns one number from -1 to 1 for each bar. For your own prices, use `uv run fluke data csv prices.csv`; the file needs the columns `date` and `close`.

**Work on it.** Also needed: Node.js 26.15.1, pnpm 12.30.1 and [just](https://just.systems) 1.60.0.

```sh
just setup                       # install the locked packages of both languages
pnpm --dir lab exec playwright install chromium-headless-shell firefox
pnpm --dir lab dev               # start the lab on your computer
```

## Benchmarks

AMD Ryzen 5 7600 with 6 cores and 12 threads, 32 GB, Windows 11.

| Target | Goal | Measured |
|---|---|---|
| Wrong verdicts without any signal, 10, 100 and 1,000 trials | at most 5 % | 2.1, 1.4 and 0.7 % |
| The reality check alone, 10 trials | no target | 5.0 % (4.7 to 5.3), **above 5 % is not excluded** |
| Leaking strategies that are found | 12 of 12 | 21 of 21 of its own, 60 of 62 of another author |
| Clean strategies with an alarm | 0 of 12 | 0 of 20 of its own, 0 of 59 of another author |
| 90 % ranges of the models, all bars | 88 to 92 % | 90.0 % in each of four kinds of markets |
| 10,000 variants over 50,000 bars, 12 threads | at most 10 s | 3.4 s (2.6 to 4.8), without 0.7 s of compiling |
| First load of the lab, compressed | at most 250 KB | 203 KB, all files of the site |
| Race of 1,000 rules in the browser | 60 pictures per second on a mid-range laptop | 60 on this computer, 55 with its processor slowed down to a quarter; **no laptop was tried** ([details](docs/results.md#speed-of-the-lab)) |

<details>
<summary>How often a real edge is found</summary>

Verdict "not explained by luck alone" for a planted signal, with 10 trials and costs:

| True Sharpe ratio | 500 returns | 1,250 | 2,500 | 5,000 |
|---|---:|---:|---:|---:|
| 0.5 | 1.4 % | 1.2 % | 0.8 % | 0.7 % |
| 1.0 | 5.2 % | 8.6 % | 14.3 % | 26.4 % |
| 1.5 | 13.0 % | 31.3 % | 61.4 % | 89.9 % |
| 2.0 | 30.4 % | 68.9 % | 93.9 % | 99.9 % |
| 3.0 | 73.6 % | 98.7 % | 100.0 % | 100.0 % |

A ratio of 0.5 is hardly ever found, and more bars do not help, because the costs leave about half of it.

</details>

### Real returns

Somebody tries 72 well-known rules in ten US industry portfolios and takes the best of the 720 results after costs.

| | 1926 to 1989 | 1990 to October 2026 |
|---|---|---|
| Best Sharpe ratio in the search, after costs | 1.16 | 0.71 |
| Holding the same portfolio in that time | 0.67 | 0.66 |
| The winner in the final period, on new data | 1.30, p = 0.00004 | 0.22, p = 0.23 |
| Verdict | not explained by luck alone | consistent with luck |

The early verdict does not mean that anybody could have earned this. Trading cost much more than assumed then, many stocks were not traded each day, and these returns have been searched for decades. The late one does not mean that there is nothing. [The study](docs/results.md#well-known-rules-on-real-returns) compares both with 1,000 worlds of luck and lists what it cannot tell.

## Running tests

```sh
just check      # all parts below except golden, one after the other
just lint       # format, lint and types of the package
just tests      # tests of the package
just bounds     # the same tests with bounds checks in the compiled code
just lab        # types, lint, unit tests and build of the lab
just e2e        # the built lab in Chromium and Firefox, headless, with the real engine
just site       # the site as it is published: its files, its forecast, both languages, also without a network
just golden     # compute all answers for the browser engine anew; takes minutes
```

`just python` is `lint` and `tests` together. The Python tests run in three processes; `FLUKE_WORKERS` sets another number.

Among other things the tests check that 1 and 12 threads give the same bits, that a second engine in plain Python with 60 digits agrees, that worked examples of the papers come out, and that no text of the project gives a recommendation.

## CI

- **python:** three jobs side by side, `lint`, `tests` and `bounds`, each on Linux and Windows.
- **lab:** types, lint, unit tests and build, on Linux and Windows.
- **browser:** the browser tests with axe, and a look at the site as it is published, on Linux and Windows.
- **supply-chain:** secrets in the whole history, known vulnerabilities, risky settings.
- **pages:** puts the lab of the main branch on GitHub Pages after all checks have passed.
- **release:** builds everything again for a version tag, tries the packages on both systems, and makes a draft that a person publishes.

## Security notes

- **`fluke check` and `fluke run` run your file with all your rights.** There is no sandbox, so check no file that you would not start yourself.
- **Nothing leaves the page.** The content security policy allows no other origin. The lab has no account, no cookies and no statistics about visitors.
- **Files are hostile input.** CSV files and downloads have limits for size and form, and texts from them are never markup.
- **No function takes a model file.** LightGBM can write outside its memory when it reads a crafted one, so Fluke only uses models that it trained itself ([accepted advisory](docs/versions.md#accepted-advisories)).
- **The ledger protects from forgetting, not from cheating.** Its checksums contain no secret, and nothing stops a new ledger for each attempt ([what it cannot enforce](docs/methods/ledger.md#what-it-cannot-enforce)).

## Data and its terms

The repository and the site contain made-up prices and derived figures only.

- **Kenneth R. French data library.** `uv run fluke data french` shows where the terms are, and downloads only with `--accept-terms`, to a folder outside of any repository. The library allows statistics, charts and figures, and no redistribution. The returns are © Eugene F. Fama and Kenneth R. French.
- **Your own prices** stay on your computer. You are responsible for the right to use them.
- **Binance public data** was looked at and is not used, because of its terms.

What was read and when is in [docs/data.md](docs/data.md).

## Project status

Version 1.0.0. What changed is in [CHANGELOG.md](CHANGELOG.md).

| Phase | Scope | Status |
|---|---|---|
| 0 | Builds for both languages, CI, decisions, terms of the data | Done |
| 1 | Markets and the engine | Done |
| 2 | Trial ledger and look-ahead detector | Done |
| 3 | Statistics, verdict, error rates | Done |
| 4 | Models and their study | Done |
| 5 | Engine for the browser | Done |
| 6 | Lab | Done |
| 7 | Study on real returns, reports, release | Done |

### Known limitations

- **Weak edges are called luck.** The verdict is strict on purpose. Many trials that differ a lot make it stricter: with a hundred other trials in the ledger, it found 4.0 % instead of 68.9 % of the edges with a ratio of 2 ([the whole way of a user](docs/results.md#the-whole-way-of-a-user)).
- **The error rates hold for these made-up markets.** Real ones have properties that no generator here has.
- **Returns with a very long memory make it too sure.** With 500 returns that each keep 97 % of the one before, the verdict on a single trial was wrong in 8.7 % of the runs.
- **Two known gaps of the detector.** No built-in market has a jump that comes back, and none has holidays, so rules that look ahead only there can pass. Give it a market that has them with `--market`.
- **Tries that never reached the ledger are not known,** nor is an idea that came from looking at a chart of the same prices.
- **The engine is simple.** One instrument, trades at the closing price, no interest, no dividends, and no price for borrowing.
- **The lab forgets.** Its ledger is in the memory of the page and ends with it.
- **Not tried:** Safari, a real phone, a screen reader, and macOS.

## Project structure

```text
fluke/
├── src/fluke/
│   ├── data/        Made-up markets, CSV files, the French library, storage
│   ├── strategies/  Built-in rules, and the loader for yours
│   ├── engine/      Signals to results, with costs
│   ├── honesty/     Ledger, look-ahead detector, statistics, verdict
│   ├── validate/    Folds without overlap in time
│   └── models/      Volatility, range and direction
├── studies/         Designs, programs and results of the studies
├── golden/          Questions and answers that both engines share
├── lab/             The lab, its engine in TypeScript, its browser tests
├── tests/           Tests of the package
└── docs/            Methods, results, decisions, terms of the data
```

## Documentation

| Document | Contents |
|---|---|
| [docs/results.md](docs/results.md) | Every target with what was measured, and all studies |
| [docs/methods/verdict.md](docs/methods/verdict.md) | When there is a verdict, the four steps, and what it does not know |
| [docs/methods/statistics.md](docs/methods/statistics.md) | The formulas with their papers, the choices and the weaknesses |
| [docs/methods/leakage.md](docs/methods/leakage.md) | The look-ahead detector, what it cannot find, and both blind tests |
| [docs/methods/ledger.md](docs/methods/ledger.md) | What counts as a trial, and what cannot be enforced |
| [docs/methods/engine.md](docs/methods/engine.md) | From signals to results, costs, metrics |
| [docs/methods/markets.md](docs/methods/markets.md) | Made-up markets, worlds of luck, and the checks of files |
| [docs/methods/models.md](docs/methods/models.md) | Forecasts, purged folds, calibration |
| [docs/methods/browser-engine.md](docs/methods/browser-engine.md) | The engine of the lab, and where it differs from Python |
| [docs/adr](docs/adr) | Decisions: [0001](docs/adr/0001-position-on-the-next-bar.md) position on the next bar, [0002](docs/adr/0002-two-engines.md) two engines, [0003](docs/adr/0003-synthetic-markets-as-ground-truth.md) made-up markets as the truth, [0004](docs/adr/0004-no-recommendations.md) no recommendations, [0005](docs/adr/0005-prices-are-not-redistributed.md) prices are not passed on, [0006](docs/adr/0006-name.md) the name |
| [docs/data.md](docs/data.md) | Sources of prices and their terms |
| [docs/DECISIONS.md](docs/DECISIONS.md), [docs/BACKLOG.md](docs/BACKLOG.md) | Small decisions, and ideas outside the scope |

## License

Apache-2.0, see [LICENSE](LICENSE). [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) lists the works of others in the lab. The prices of the French library are not part of this licence.
