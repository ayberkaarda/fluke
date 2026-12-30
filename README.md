# Fluke

Is a trading strategy skill or luck? A laboratory that counts the trials, looks for leaks from the future and charges the costs. In work.

This is a tool for learning statistics. It gives no investment advice.

## What works so far

```sh
uv run fluke data synthetic --weather clusters --signal momentum --sharpe 1.5
uv run fluke data csv prices.csv
uv run fluke data french
uv run fluke check my_strategy.py
uv run fluke run my_strategy.py --market prices.parquet --ledger study.ledger --fee 0.001 --spread 0.0005 --slippage 0.1
uv run fluke race
uv run fluke study
uv run fluke bench
```

Synthetic markets with a known answer, prices of your own from a CSV file, daily returns of US industries for local use, a tested engine with costs, a ledger that counts every variant before its result is known, a detector for signals that use the future, and a verdict: consistent with luck, or not explained by luck alone. `race` lets 1,000 rules toss a coin, picks the best one and shows it new bars, and `study` runs the published studies again. `check` and `run` run your file with all your rights, without a sandbox. [Markets](docs/methods/markets.md), [engine](docs/methods/engine.md), [ledger](docs/methods/ledger.md), [detector](docs/methods/leakage.md), [statistics](docs/methods/statistics.md) and [verdict](docs/methods/verdict.md) say what they do and where they are weak. [Results](docs/results.md) has the measured speed and how often the verdict is wrong.

## Development

Needed: [uv](https://docs.astral.sh/uv/) 0.13.9, Node.js 26.15.1, pnpm 12.30.1 and [just](https://just.systems/) 1.60.0.

```sh
just setup
pnpm --dir lab exec playwright install chromium-headless-shell firefox
just check
```

[Decisions](docs/adr) · [Data and its terms](docs/data.md) · [Versions](docs/versions.md)
