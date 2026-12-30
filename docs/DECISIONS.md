# Decisions

Small choices that are cheap to reverse. Larger ones are in [docs/adr](adr).

| Date | Decision | Reason |
|---|---|---|
| 2026-12-30 | The lab opens in Turkish if the browser asks for Turkish first, otherwise in English | Most visitors come from the repository, which is in English |
| 2026-12-30 | English is the source of the texts, and Turkish has to have the same keys | The compiler then reports a missing translation |
| 2026-12-30 | The content security policy is a `meta` element | GitHub Pages cannot send headers |
| 2026-12-30 | All libraries of the plan are locked from the first day, also those that later phases use | The set was resolved as a whole |
| 2026-12-30 | There is no `.env.example` | The project has no secrets and no required settings |
| 2026-12-30 | The public files of Binance are not a source, although the plan named them | A download binds the user to a duty of compensation and to terms that could not be read, and derived figures would need another licence. See [data](data.md) |
| 2026-12-30 | No function takes a path to a model file | LightGBM 4.7.0 can write outside its memory when it reads a crafted model. Fluke only uses models that it trained in the same run |
| 2026-12-30 | `time` is the opening of a bar, and values that a source does not give are NaN | Sources name bars by their opening, and a guessed value would be a silent repair |
| 2026-12-30 | The planted signal adds a constant expected return, independent of the volatility of the moment | The Sharpe ratio of its follower is then exact in every world and not an approximation |
| 2026-12-30 | Settings for which the stated truth of a synthetic market would not hold are refused | All error rates rest on this truth. A warning would be overlooked |
| 2026-12-30 | A null world has an unknown Sharpe ratio, not 0 | Only the average over many null worlds is known |
| 2026-12-30 | Prices from 1e-100 to 1e100 and moves up to 1,000 times are the only ones that are accepted | One check at the door instead of special cases in every formula |
| 2026-12-30 | Signals are computed with one Numba thread | The same result with 1 and 12 threads matters more than the time it takes |
| 2026-12-30 | The ledger is an argument of `backtest`, and there is none in the memory only | Whoever wants a result has to say where its trials are counted |
| 2026-12-30 | A trial is known by its signals and prices, not by its name | A renamed variant is no new try, and a changed one under the old name is |
| 2026-12-30 | The detector uses one strategy object for all runs, short series first | The engine does the same, so a rule that remembers earlier calls shows itself |
| 2026-12-30 | The best answer of the detector is `nothing-found` | It cannot prove that there is no leak |
| 2026-12-30 | `fluke check` runs the file without a sandbox and says so | Python has no reliable sandbox, and a weak one would promise too much |
| 2026-12-30 | A verdict against luck needs both the reality check and the deflated Sharpe ratio | The first one is close to its level, the second one strict. The price is shown as the detection rate of each |
| 2026-12-30 | The probability of overfitting is shown and does not decide | Its own paper says that it is high if all variants are equally good |
| 2026-12-30 | The corrections are applied in the order look-ahead, costs, trials, new data | The order changes the shares. The reasons are in [verdict](methods/verdict.md#the-steps) |
| 2026-12-30 | `Evidence` checks itself when it is made | A verdict cannot be asked for without the checks, and the type checker sees it, too |
| 2026-12-30 | The reality check uses all trials of the ledger at once, and not a share of the level | The share could be raised after seeing the results, by adding copies of the winner. One more rival can only make the joint test stricter |
| 2026-12-30 | The ledger keeps 65 numbers for each result | All that both tests need of a variant that is not shown |
| 2026-12-30 | Both tests cut the returns into groups of neighbours | Returns that depend on the ones before made them too sure. Groups with the distribution of Student hold up better in short series than an estimated variance |
| 2026-12-30 | A study that has opened its final period needs a result in new bars for every later verdict | Otherwise a bad end could be left out |
| 2026-12-30 | A strategy gets the final bars one by one | It cannot look ahead in them, so nothing has to be detected |
| 2026-12-30 | Less than 500 returns give no verdict | The error rates were not measured for less |
| 2026-12-30 | The design of the error-rate study was committed before its main run | Nothing can be tuned to the result, and everybody can check it |
| 2026-12-30 | The detector gives every run a strategy that has seen nothing | A backtest does the same, and a table that the first call fills would hide its leak |
| 2026-12-30 | A tie that rounding decides is reported as a leak, with advice how to find out | It cannot be told apart from a real one, and a weaker check would miss leaks |
| 2026-12-30 | The tolerance of the detector depends on the size of the positions | The Sharpe ratio does not depend on it, so tiny positions could hide a leak |
| 2026-12-30 | Synthetic markets have no drift | Without it, "no signal" means that no rule can expect to earn anything, also one that is always long |
| 2026-12-30 | Slippage uses the volatility of the last 20 returns | It has to be known at the trade, and one month of daily bars is a common length |
| 2026-12-30 | Prices of real markets cannot be stored inside of a Git repository | A rule that the code enforces is not forgotten |
| 2026-12-30 | `fluke data french` needs `--accept-terms` | Nobody should agree to terms without knowing it |
| 2026-12-30 | The command line speaks English only, the lab English and Turkish | The command line is for developers |
| 2026-12-30 | PyArrow writes the Parquet files directly | It keeps the facts about a market inside the file. Polars is for the tables of the studies |
| 2026-12-30 | `fluke run --report` writes the report and `fluke report` reads it | A command that computed everything again would open the final period twice |
| 2026-12-30 | The commit in a result is the one of Fluke's own files, or none | An installed package does not know about the repository in which somebody happens to work |
| 2026-12-30 | A release is a draft until a person publishes it, and the lab is not published without its forecast | Both would be seen by others at once |
| 2026-12-30 | The lab gets its forecast from the published study by `python -m studies.lab_forecast` | Nothing is computed again, so the page and the study cannot say different things |
| 2026-12-30 | `fluke study` runs the studies of the repository, which are not in the package | They need the tests and their designs, and a result belongs to a commit |
| 2026-12-30 | `fluke race` has a ledger of its own that is thrown away | A coin is no idea of the user, and 1,000 of them would only weaken a study |
| 2026-12-30 | The study on real returns ends in one verdict for each period, on the best of all rules in all portfolios | Whoever tries everything keeps the best, so this is the one to judge |
