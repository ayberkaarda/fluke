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
| No verdict without costs or without a look-ahead check | `judge` takes `Evidence` only, and `Evidence.of` answers with a reason instead of evidence. The classes have private fields, so the compiler refuses an object that merely looks the same, and so does the engine while it runs. This includes the report of the detector. New data have to be of the same rule, market, study and costs, and at least 100 returns |
| A verdict or none | `Verdict` is a `Judgement` or a `NoVerdict`. The second one has no conclusion that a page could show |
| New data are new once | Only `audit` and `race` open them. This is noted first, and what a rule reached there is remembered |
| Tries and openings belong to the bars | All studies of a page share one memory, see [below](#one-memory-for-all-studies) |
| The true answer comes last | What is known about a market does not contain it. It has a question of its own |

The peeking rule of the lab does not touch the engine. It is a rule that reads the next close, and the detector finds it like any other.

## One memory for all studies

In Python a study is a file, and a second file knows nothing of the first. In the page that would be too easy: a race over 1,000 coins shows which one does well in the new data, and a second study could present this coin as its first try. With separate memories, this gave a verdict against luck in 23 of 40 random walks without any signal. With one memory it is none.

So the page keeps one list. A verdict counts

- all tries of its own study, in all markets, as in Python;
- and all tries of all other studies in the same bars. New data that anybody has opened are no longer new.

Bars are compared by their time and their return, not by the name of the market. A file that was written in another way, with all prices doubled, or with a later end is the same data. Two markets are the same if they share more than 1 % of the returns of the shorter one. To forget a market frees its memory and not its history.

A market that had its race can therefore get no verdict against luck any more. The page takes another seed for that.

A file with other dates is other data, whatever its prices are.

This ends where the page ends. Whoever loads it again starts with an empty list, and so does a second tab. Tries are counted when rules run: whoever makes a longer market with the same seed sees closes that are still closed in the shorter one, and this alone is not noticed. A search in them is.

## How the two engines are compared

`studies/golden.py` asks the Python package questions and writes them to `golden` with the answers: random numbers, five worlds, 43 rules in each of them, positions of any size, a total loss before and in the new data, the tests, the detector, the new data, whole studies with several questions to one ledger, and CSV files. Beside these chosen questions there are 323 random ones in 130 studies, half about made-up worlds and half about files with ties, flat stretches, jumps and very few rows. Each study gets an engine of its own, as in a page that was just loaded. The browser engine has to give the same answers. This runs in Node.js, and in Chromium and Firefox with the built and minified code. Whole studies go through the worker, like those of the page. On the other side, a Python test fails if the files are not what the package would write now.

| Command | What it does | In `just check` and CI |
|---|---|---|
| `just lab`, `just e2e` | the browser engine answers every question of every file, in Node.js and in both browsers | all of it |
| `just python`, `just bounds` | the package answers the chosen questions and the first 8 of the 130 random studies again | all of it |
| `just golden` | the package answers everything again, which takes minutes | no. Run it after a change to the package that may change a result |
| `uv run python -m studies.golden` | writes the files | no |

**To the last bit** the same are:

- the random bits, uniform numbers, whole numbers, shuffles and multinomial draws of NumPy;
- the signals of all rules, compared by their SHA-256;
- the costs of each bar, the net return of each bar, and what is made of them by adding, multiplying, dividing and taking square roots: mean, deviation, Sharpe ratio, turnover, exposure, sums of 64 groups;
- the p-value of the reality check and the probability of overfitting, because both are counts;
- what the detector finds: the first and the largest leak, their bars and sizes, if no two returns and no two volumes are equal (see below);
- all counts of the ledger, and the conclusion.

This works because both languages compute with the same 64-bit numbers and the same order of steps, and because Numba is not allowed to reorder them.

**Within 1e-11** of the value, or within 1e-14 for values under 0.001, are the numbers that go through a logarithm, an exponential, a power or an angle. The standard of floating-point numbers does not say how to round these, so C libraries and browsers differ in the last digits:

- total and annual return and the largest drawdown (`log1p`, `expm1`);
- the normal and Student's distribution, and with them the deflated ratio, the p-value of new data, and all intervals;
- skewness, kurtosis and the length of the blocks (powers; Python also takes the covariances from a Fourier transform and the browser from their definition);
- the closes of a world, because one normal number in some thousands comes from the tail and needs a logarithm. The volumes are exponentials.

On the development computer, 17,047 values are the same to the last bit as they have to be. Of 20,225 others, 19,643 are the same in Chromium and 19,642 in Firefox, and the largest difference is 1.1e-13.

A decision could turn out differently if a number lay within such a distance of its threshold. The golden cases have none, and nothing else excludes it.

**That a difference is noticed** is tested, too: one changed golden value in each of seven places, a wrong count in a chosen and in a random study, and all prices one bar too late each make the comparison fail. By hand, 33 parts of the engine were removed or changed one at a time, among them the shift of one bar, the bar of the costs, the ruin, the count of other trials, the memory of other studies, the limits of length and the costs of each curve. Each time at least one test in Node.js failed.

## What is not the same

| | Python | Browser |
|---|---|---|
| Strategies | any code | the built-in families, and the same with the peeking mistake |
| Detector | also looks for rules that throw dice, remember earlier calls or fail | its rules are pure functions of the closes, so none of this can happen |
| Places of the detector | half of them lie at the largest moves and volumes. Equal ones come in the order in which NumPy sorts them, which is not fixed and differs between processors | equal ones come in the order of time. So in files with ties the first leak can be found at another bar. Whether there is one was the same in all comparisons |
| What is left of a leaking rule | the best rule is asked again at every bar, in markets up to 5,000 bars, and counts as one more try. For a coin next to a rule that peeks this is a new try, because the first bar is always 0 | the same rule without `peek`, in markets of any length. An honest rule stays the same and is no new try, so the count can be lower by one |
| New data | the strategy is asked again at every bar, for at most 20,000 | a rule that peeks cannot be passed at all, so the signals are computed at once |
| Band reversal and breakouts | every window is read again | running sums and a queue. Where a running sum is too close to the edge of the band to be sure, the bar is computed as in Python. A test with 150 awkward series finds no difference |
| Ledger | a file with checksums | in the memory of the worker, gone with the page |
| Worlds | all settings | the length, the seed, the volatility and the signal; other settings have their defaults |
| CSV | 200 MB, 2,000,000 rows, all forms of ISO 8601 | 20 MB, 100,000 rows, no week dates, only `T` or a blank before the time, no blank and no seconds in a zone. A byte order mark at the start of a value is ignored, and a quoted value over several lines may be longer than 131,072 characters. All kinds of problems are listed at once, where Python lists unreadable values first |

## Luck, as the page shows it

`luck` answers another question than the verdict. It lets the same rules run in up to 1,000 markets without a signal and keeps the best total return of each. For a made-up market these are worlds with the same settings, but without the signal and with seeds that no world of the user can have. For own prices they are the same daily changes in another order. A rule that lost everything in the old data earns nothing in the new, as everywhere. Those of the new data are shuffled separately and only after they were opened.

The reality check in the verdict resamples the one market and compares Sharpe ratios. The two numbers differ and must not be shown as one.

## Published files

`fluke.report` has the shape of two files, each with a version: a report of a verdict, and the forecast that the lab shows. `studies/lab_types.py` turns the classes into a Zod schema, from which TypeScript takes its types; a test fails if it is old, and a limit that this step does not know is an error. The page refuses a file that does not fit or contradicts itself, such as a range whose low end is above the high one. A file of another version is treated as missing. No command writes a report yet.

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
