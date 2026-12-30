# Browser engine

The lab has an engine of its own, because Python does not run in the page ([ADR 0002](../adr/0002-two-engines.md)). It is a port of the markets, the rules, the engine, the ledger, the look-ahead detector, the tests and the verdict to TypeScript. It runs in a worker, so the page stays free while it computes.

The page imports `connect` from `lab/src/engine/client.ts` and the types from `api.ts`, and nothing else:

```ts
const engine = connect();
const study = await engine.openStudy();
const { id: market } = await engine.makeMarket({ weather: "clusters", seed: 1, searchReturns: 756, finalReturns: 504 });
const { verdict } = await engine.audit({ study, market, rules, costs, openFinal: true });
```

## What cannot be switched off

| Rule | How it is kept |
|---|---|
| A signal at bar *t* earns the return from *t* to *t + 1* | There is one kernel for results, and it has no option for the shift |
| A try is counted before its result | `Results` has a private constructor. The only function that calls it writes the tries to the ledger first. Nothing can interrupt it between the entry and the result, so a cancelled question leaves no try without one |
| No verdict without costs or without a look-ahead check | `judge` takes `Evidence` only, and `Evidence.of` answers with a reason instead of evidence. The classes have private fields, so the compiler refuses an object that merely looks the same, and so does the engine while it runs |
| A verdict or none | `Verdict` is a `Judgement` or a `NoVerdict`. The second one has no conclusion that a page could show |
| New data are new once | Only `audit` and `race` open them. The ledger notes it first and remembers what a rule reached there |
| The true answer comes last | What is known about a market does not contain it. It has a question of its own |

The peeking rule of the lab does not touch the engine. It is a rule that reads the next close, and the detector finds it like any other.

## How the two engines are compared

`studies/golden.py` asks the Python package questions and writes them to `golden` with the answers: random numbers, five worlds, 43 rules in each of them, positions of any size, a total loss, the tests, the detector, the new data, whole studies with several questions to one ledger, and CSV files. The browser engine has to give the same answers. This runs in Node.js, and in Chromium and Firefox with the built and minified code. Whole studies go through the worker, like those of the page. On the other side, a Python test fails if the files are not what the package would write now.

Commands: `uv run python -m studies.golden` writes the files, `just e2e` compares.

**To the last bit** the same are:

- the random bits, uniform numbers, whole numbers, shuffles and multinomial draws of NumPy;
- the signals of all rules, compared by their SHA-256;
- the costs of each bar, the net return of each bar, and what is made of them by adding, multiplying, dividing and taking square roots: mean, deviation, Sharpe ratio, turnover, exposure, sums of 64 groups;
- the p-value of the reality check and the probability of overfitting, because both are counts;
- what the detector finds: the first and the largest leak, their bars and sizes;
- all counts of the ledger, and the conclusion.

This works because both languages compute with the same 64-bit numbers and the same order of steps, and because Numba is not allowed to reorder them.

**Within 1e-11** of the value, or within 1e-14 for values under 0.001, are the numbers that go through a logarithm, an exponential, a power or an angle. The standard of floating-point numbers does not say how to round these, so C libraries and browsers differ in the last digits:

- total and annual return and the largest drawdown (`log1p`, `expm1`);
- the normal and Student's distribution, and with them the deflated ratio, the p-value of new data, and all intervals;
- skewness, kurtosis and the length of the blocks (powers; Python also takes the covariances from a Fourier transform and the browser from their definition);
- the closes of a world, because one normal number in some thousands comes from the tail and needs a logarithm. The volumes are exponentials.

On the development computer, 13,889 values are the same to the last bit as they have to be. Of 18,644 others, 18,103 are the same in Chromium and 18,099 in Firefox, and the largest difference is 3e-14.

A decision could turn out differently if a number lay within such a distance of its threshold. The golden cases have none, and nothing else excludes it.

**That a difference is noticed** is tested, too: one changed golden value in each of seven places, a wrong count in a study, and all prices one bar too late each make the comparison fail. By hand, the shift of one bar, the bar of the costs, the count of other trials and the threshold for the best of many were removed one at a time; each time at least one part failed.

## What is not the same

| | Python | Browser |
|---|---|---|
| Strategies | any code | the built-in families, and the same with the peeking mistake |
| Detector | also looks for rules that throw dice, remember earlier calls or fail | its rules are pure functions of the closes, so none of this can happen |
| New data | the strategy is asked again at every bar | a rule that peeks cannot be passed at all, so the signals are computed at once |
| Band reversal and breakouts | every window is read again | running sums and a queue. Where a running sum is too close to the edge of the band to be sure, the bar is computed as in Python. A test with 150 awkward series finds no difference |
| Ledger | a file with checksums | in the memory of the worker, gone with the page |
| Worlds | all settings | the length, the seed, the volatility and the signal; other settings have their defaults |
| CSV | 200 MB, 2,000,000 rows, all forms of ISO 8601 | 20 MB, 100,000 rows, no week dates. All kinds of problems are listed at once, where Python lists unreadable values first |

## Luck, as the page shows it

`luck` answers another question than the verdict. It lets the same rules run in up to 1,000 markets without a signal and keeps the best total return of each. For a made-up market these are worlds with the same settings, but without the signal and with seeds from 2^40 on. For own prices they are the same daily changes in another order. Those of the new data are shuffled separately and only after they were opened.

The reality check in the verdict resamples the one market and compares Sharpe ratios. The two numbers differ and must not be shown as one.

## Published files

`fluke.report` has the shape of two files, each with a version: a report of a verdict, and the forecast that the lab shows. `studies/lab_types.py` turns the classes into a Zod schema, from which TypeScript takes its types; a test fails if it is old. The page refuses a file that does not fit. No command writes a report yet.

## Own prices

The file is read in the worker and sent nowhere. It is limited in size, rows, columns and length of a line. Its content is only ever text: a message has at most 30 characters of a value, with control characters made visible. The last 40 % of the bars become the new data, if these are at least 100.

## Speed

Measure it with `pnpm --dir lab bench` on a quiet computer. **The figure is open.** During development a long study occupied the processor, and a time measured next to it would say little.

The drawing of the race is not part of this engine. It hands over the capital of all rules at every bar in one block of memory, in the order in which a frame needs it.

## Known weaknesses

- The comparison covers what the golden files ask. A question of another kind can still differ.
- Safari was not tested, nor a phone.
- A mistake in a definition is the same in both engines and does not show. The [checks of the Python engine](engine.md#how-it-is-checked) are about that.
- The names of the private fields stop mistakes and not intent: the code runs on the computer of the visitor.
