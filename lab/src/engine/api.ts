/**
 * What the page can ask the engine in the worker. This file has types and limits only, so that
 * importing it costs nothing. `connect` in client.ts starts the worker and returns an `Engine`.
 *
 * Rules that no caller can switch off, as in the Python package:
 * - a signal at the close of bar t earns the return from t to t + 1;
 * - a try is counted in the study before its result is computed;
 * - there is no verdict without costs, or without a look-ahead check of the same rules in the same
 *   market. `Verdict` is then a `NoVerdict` with the reason, and has no conclusion to show;
 * - new data are opened by `audit` or `race` only, and each opening is remembered;
 * - tries and openings belong to the bars, for as long as the page is open. What one study did to
 *   them counts in every other study that looks at the same bars, also if they come from another file
 *   or from a market of another length.
 *
 * All texts are codes. The page translates them.
 */

// Markets ---------------------------------------------------------------------------------------

export type Weather = "random-walk" | "clusters" | "heavy-tails" | "regimes";
export type SignalKind = "momentum" | "reversal" | "hidden" | "periods";

/** The settings of a made-up market, as `World` in Python. The same settings and seed give the
 * same market there and here. */
export interface World {
  readonly weather: Weather;
  /** A whole number from 0 to 2^53 - 1. */
  readonly seed: number;
  /** Returns in the old data, in which rules are searched. */
  readonly searchReturns: number;
  /** Returns in the new data. They stay closed until `audit` or `race` opens them. May be 0. */
  readonly finalReturns: number;
  /** Standard deviation of the return of one bar. 0.01 if left out. */
  readonly volatility?: number;
  readonly signal?: PlantedSignal;
}

export interface PlantedSignal {
  readonly kind: SignalKind;
  /** How far momentum looks back, or how long a coin counts. 1 for `hidden`. */
  readonly bars: number;
  /** Annual Sharpe ratio before costs of a strategy that follows the signal exactly. */
  readonly sharpe: number;
}

export type MarketId = string & { readonly brand: "market" };

/** What may be known about a market before anything was tried. The true answer is not in here. */
export interface MarketInfo {
  readonly id: MarketId;
  readonly source: "synthetic" | "own-file";
  readonly name: string;
  readonly searchReturns: number;
  readonly finalReturns: number;
  readonly barsPerYear: number;
  /** Milliseconds since 1970 of each bar of the old data: `searchReturns + 1` values. */
  readonly searchTimes: Float64Array;
  /** The closes at these times. Those of the new data are never handed out. */
  readonly searchCloses: Float64Array;
  readonly firstTime: number;
  /** Of the last bar of the new data. */
  readonly lastTime: number;
  /** What is odd about the prices of a file. Always empty for made-up markets. */
  readonly findings: readonly Finding[];
  /** Findings beyond the ones that are listed. */
  readonly moreFindings: number;
}

/** The true answer of a made-up market. Ask for it after the visitor has guessed. */
export interface Truth {
  /** Whether there is a signal that a rule could follow. */
  readonly hasSignal: boolean;
  readonly signal: PlantedSignal | null;
  /** Annual Sharpe ratio before costs of the one who follows it exactly, or 0. */
  readonly sharpe: number;
}

// Rules and costs -------------------------------------------------------------------------------

/** One rule with its settings. The families are those of `fluke.strategies`. */
export type HonestRule =
  | { readonly family: "crossings"; readonly short: number; readonly long: number; readonly peek?: false }
  | { readonly family: "momentum"; readonly bars: number; readonly peek?: false }
  | { readonly family: "breakouts"; readonly bars: number; readonly peek?: false }
  /** `width` is half the width of the band in standard deviations. */
  | { readonly family: "band-reversal"; readonly bars: number; readonly width: number; readonly peek?: false }
  /** Coin number `coin` of a seed, thrown again every `hold` bars. */
  | { readonly family: "coin-flips"; readonly hold: number; readonly seed: number; readonly coin: number; readonly peek?: false };

/** The same rule with the built-in mistake: it reads the next close as if it were known. The
 * engine and its shift stay as they are. A coin reads nothing, so it cannot peek. */
export type PeekingRule = Exclude<HonestRule, { family: "coin-flips" }> extends infer R
  ? R extends HonestRule
    ? Omit<R, "peek"> & { readonly peek: true }
    : never
  : never;

export type Rule = HonestRule | PeekingRule;
export type Family = HonestRule["family"];

/** Every part has to be stated, as a fraction of the traded amount. */
export interface Costs {
  /** 0 to 0.5. */
  readonly fee: number;
  /** Between bid and ask, 0 to 0.5. A trade pays half of it. */
  readonly spread: number;
  /** Multiple of the usual size of a move, 0 to 10. */
  readonly slippage: number;
}

// Runs ------------------------------------------------------------------------------------------

/** `fluke.engine.Metrics` for one rule. NaN where a value is not defined. */
export interface Metrics {
  /** Final capital divided by the first one, minus 1. */
  readonly totalReturn: number;
  readonly annualReturn: number;
  readonly annualVolatility: number;
  /** Annual. NaN if the returns do not vary. */
  readonly sharpe: number;
  readonly maxDrawdown: number;
  readonly annualTurnover: number;
  readonly exposure: number;
  /** Sum of all costs, each as a fraction of the capital of its time. */
  readonly costs: number;
  readonly ruined: boolean;
}

export interface Path {
  readonly metrics: Metrics;
  /** Capital after each return, beginning with 1: one value more than there are returns. */
  readonly capital: Float64Array;
}

export interface RunRequest {
  readonly study: StudyId;
  readonly market: MarketId;
  /** 1 to `LIMITS.rules`. */
  readonly rules: readonly Rule[];
  readonly costs: Costs;
}

export interface RunResult {
  /** One for each rule, in the order in which they were asked for. */
  readonly rules: readonly RunOfRule[];
  /** Always long, with the same costs. A yardstick and not a try. */
  readonly buyAndHold: Path;
  readonly count: LedgerCount;
}

export interface RunOfRule {
  readonly rule: Rule;
  /** Without costs and before any check. Say so next to every figure of it. */
  readonly gross: Path;
  /** After costs. */
  readonly net: Path;
  /** Whether the same signals were counted in this market before. Then this was no new try. */
  readonly seenBefore: boolean;
}

// The race --------------------------------------------------------------------------------------

export interface RaceRequest {
  readonly study: StudyId;
  readonly market: MarketId;
  readonly rules: readonly HonestRule[];
  readonly costs: Costs;
  /** Returns in one month of the count of good months. */
  readonly month: number;
}

/** All rules over old and new data at once. All of them count as tries in these bars, and the new
 * data as opened, for every study. So a market that had its race gets no verdict against luck any
 * more: take another seed for that. */
export interface RaceResult {
  readonly rules: number;
  readonly old: RacePart;
  /** The capital starts again at 1. A rule that lost everything in the old data stays there. */
  readonly fresh: RacePart;
  /** The rule with the largest capital at the end of the old data. */
  readonly winner: number;
  readonly count: LedgerCount;
}

export interface RacePart {
  /** 0 if the market has no new data. */
  readonly returns: number;
  /** After costs. Rule r after t returns is at `t * rules + r`, for t from 0 to `returns`. */
  readonly capital: Float32Array;
  /** Rules from the largest capital at the end to the smallest. */
  readonly ranking: Uint32Array;
  /** Complete months, and in how many of them each rule gained something. */
  readonly months: number;
  readonly goodMonths: Uint16Array;
}

// Luck ------------------------------------------------------------------------------------------

export interface LuckRequest {
  readonly market: MarketId;
  /** Everything that was tried. In every market without a signal the best of them counts. */
  readonly rules: readonly HonestRule[];
  readonly costs: Costs;
  /** How many markets without a signal, 1 to `LIMITS.worlds`. */
  readonly worlds: number;
  /** "search" is the old data. "final" is the new data; those of a file only after they were
   * opened, because the shuffled changes come from them. */
  readonly period: "search" | "final";
}

/**
 * What the best of these rules reaches in markets that have no signal. For a made-up market these
 * are other markets of the same kind, for a file the same daily changes in another order.
 *
 * This is a picture of luck and no part of the verdict: the reality check there resamples the one
 * market and compares Sharpe ratios. The two are different numbers. Do not show one as the other.
 */
export interface LuckResult {
  readonly worlds: number;
  readonly source: "other-markets" | "shuffled-changes";
  /** Total return after costs of the best rule in each of them. */
  readonly best: Float64Array;
  /** Total return after costs of the first rule of the request in each of them: one try. */
  readonly single: Float64Array;
  /** Where the best rule was in 90 of 100 of these markets, along the way. */
  readonly band: LuckBand;
  /** The capital of the best rule in the first `LIMITS.luckPaths` markets, on the bars of `band`:
   * market w at place i is at `w * band.at.length + i`. */
  readonly paths: Float32Array;
}

export interface LuckBand {
  /** After how many returns, from 0 to the end of the period. */
  readonly at: Uint32Array;
  /** Capital. */
  readonly low: Float64Array;
  readonly high: Float64Array;
}

// Look-ahead ------------------------------------------------------------------------------------

export interface LookAheadRequest {
  readonly market: MarketId;
  readonly rules: readonly Rule[];
}

/** `fluke.honesty.leakage`. Nothing found is no proof. */
export interface LookAheadReport {
  readonly outcome: "leak" | "nothing-found";
  /** At which places the future was taken away or replaced. */
  readonly places: number;
  /** The leak at the earliest bar. */
  readonly first: Leak | null;
  readonly largest: Leak | null;
  /** How often a signal changes, all rules together. */
  readonly changes: number;
}

export interface Leak {
  readonly method: "future taken away" | "future replaced";
  /** Its place in the request. */
  readonly rule: number;
  /** The bar of the signal, from 0. */
  readonly bar: number;
  /** The bars before this one were left as they are. */
  readonly known: number;
  readonly size: number;
}

// Verdict ---------------------------------------------------------------------------------------

export interface AuditRequest {
  readonly study: StudyId;
  readonly market: MarketId;
  /** The verdict is about the one with the highest Sharpe ratio after costs. Everything else that
   * the study has tried counts as well, whether it is in here or not. */
  readonly rules: readonly Rule[];
  readonly costs: Costs;
  /** Open the new data, if everything before allows a verdict. They are new only once.
   * Nothing is opened if the market has less than `LIMITS.finalReturns` of them. */
  readonly openFinal: boolean;
}

export interface AuditResult {
  readonly verdict: Verdict;
  /** The curves behind the steps, for the same rule. Null if there is nothing to show. */
  readonly curves: AuditCurves | null;
  readonly lookAhead: LookAheadReport | null;
  readonly count: LedgerCount;
}

export interface AuditCurves {
  readonly rule: Rule;
  /** As claimed: without costs, before any check. */
  readonly claimed: Path;
  /** Without costs, with only the bars that were known. The same as `claimed` without a leak. */
  readonly known: Path;
  /** With costs. Null if the rule looks ahead: audit the same rule without `peek`. */
  readonly paid: Path | null;
  /** In the new data, with costs, starting again at 1. A rule that lost everything before stays
   * there, and `metrics.ruined` is true. Null if they were not opened. */
  readonly fresh: Path | null;
}

export type Verdict = Judgement | NoVerdict;

export type Conclusion = "consistent with luck" | "not explained by luck alone";

export interface Judgement {
  readonly kind: "judgement";
  readonly conclusion: Conclusion;
  /** The judged rule and its place in the request. */
  readonly rule: HonestRule;
  readonly variant: number;
  readonly methods: readonly Method[];
  /** Under 10 different rules in the request there is no probability of overfitting. */
  readonly tooFewForOverfitting: boolean;
  /** Whether some methods speak against luck and others do not. */
  readonly disagreement: boolean;
  /** Always in this order: look-ahead, costs, number of trials, and new data if there are any. */
  readonly steps: readonly Step[];
  readonly returns: number;
  readonly costs: Costs;
  /** All different tries that count: `LedgerCount.trials`. */
  readonly trials: number;
  /** How many independent ones they are worth. */
  readonly effectiveTrials: number;
  /** Annual Sharpe ratio that the best of so many shows by luck alone. */
  readonly luckSharpe: number;
  readonly final: FinalOpening | null;
}

export interface NoVerdict {
  readonly kind: "no-verdict";
  readonly reason: Reason;
  /** With a leak: the step that shows what is left of the rule without the future. */
  readonly steps: readonly Step[];
}

export type Reason =
  | "not checked for look-ahead"
  | "uses bars that were not known yet"
  | "without costs"
  | "trials are missing in the ledger"
  | "too few bars"
  | "there is no result that could be judged";

export type MethodName =
  | "reality check"
  | "deflated Sharpe ratio"
  | "probability of overfitting"
  | "new data";

export interface Method {
  readonly name: MethodName;
  /** A p-value, 1 minus the deflated Sharpe ratio, or the probability of overfitting. Small values
   * speak against luck. */
  readonly value: number;
  readonly threshold: number;
  readonly againstLuck: boolean;
  /** Whether the conclusion depends on it. The probability of overfitting never decides. */
  readonly decides: boolean;
}

export type StepName = "look-ahead" | "costs" | "number of trials" | "new data";

export interface Step {
  readonly name: StepName;
  readonly before: Estimate;
  /** Null if it could not be computed. */
  readonly after: Estimate | null;
}

/** An annual Sharpe ratio with an interval of 90 % that ignores the selection. */
export interface Estimate {
  readonly value: number;
  readonly low: number;
  readonly high: number;
}

export interface FinalOpening {
  /** Milliseconds since 1970. */
  readonly opened: number;
  /** How many times new data had been opened before, by the study or in the same bars. */
  readonly earlier: number;
  /** Share of these bars that any study had used before. */
  readonly known: number;
  /** False if more than 1 of 100 were known. Mark this as "opened before". */
  readonly isNew: boolean;
  /** False if this verdict only remembers an opening and did not open anything itself. */
  readonly now: boolean;
}

// The study and its count -----------------------------------------------------------------------

export type StudyId = string & { readonly brand: "study" };

export interface LedgerCount {
  /** Different tries of the study in all markets, and those of other studies in the bars of this
   * one. A setting that was seen before is not new. */
  readonly trials: number;
  /** Those in the bars of this market, by any study. */
  readonly inMarket: number;
  /** By the study, or in the bars of this market. */
  readonly finalOpenings: number;
}

// Own prices ------------------------------------------------------------------------------------

export type CsvResult =
  | { readonly kind: "market"; readonly market: MarketInfo; readonly rows: number }
  | {
      readonly kind: "refused";
      /** The first `LIMITS.csvProblems` in the order of the lines. */
      readonly problems: readonly CsvProblem[];
      readonly more: number;
    };

export interface CsvProblem {
  /** From 1. Null if the problem is the file as a whole. */
  readonly line: number | null;
  readonly code: CsvProblemCode;
  /** The column it is about: time, open, high, low, close or volume. */
  readonly column?: string;
  /** What stands there, as plain text: short, control characters escaped. Never use it as HTML. */
  readonly text?: string;
  /** The other line of a contradiction. */
  readonly other?: number;
  /** The number of values in the line, or the limit that was exceeded. */
  readonly number?: number;
}

export type CsvProblemCode =
  | "file-too-large"
  | "not-text"
  | "line-too-long"
  | "broken-quotes"
  | "too-many-columns"
  | "column-twice"
  | "column-missing"
  | "too-many-rows"
  | "too-few-rows"
  | "wrong-number-of-values"
  | "not-a-number"
  | "not-a-time"
  | "price-out-of-range"
  | "volume-out-of-range"
  | "not-between-low-and-high"
  | "move-too-large"
  | "other-prices-for-the-same-time"
  | "not-in-the-order-of-time"
  /** More than 1,000,000 bars per year. */
  | "bars-too-close";

export interface Finding {
  readonly kind: "missing-bars" | "missing-days" | "duplicate" | "price-jump" | "reversed";
  /** Milliseconds since 1970. */
  readonly time: number;
  /** Steps until the next bar, weekdays without a bar, the repeated line, or how many times the
   * usual move. */
  readonly number?: number;
}

// The forecast ----------------------------------------------------------------------------------

/** Computed by the Python package and published as a file. The browser only shows it. */
export type ForecastResult =
  | { readonly kind: "forecast"; readonly data: ForecastData }
  /** There is no file, or it is not of this version. */
  | { readonly kind: "missing" }
  | { readonly kind: "unreadable" };

export interface ForecastData {
  readonly version: 1;
  /** The bars that one forecast is about, for example "week". */
  readonly unit: "day" | "week" | "month";
  /** Number of the first shown period, counted from the first forecast. */
  readonly first: number;
  readonly periods: readonly ForecastPeriod[];
  /** For all forecasts together and for each regime. */
  readonly coverage: readonly Coverage[];
  /** How often the direction was right if the model answers this many times. */
  readonly abstention: readonly { readonly answered: number; readonly right: number }[];
  /** How often "up" was right each time. */
  readonly alwaysUp: { readonly answered: number; readonly right: number };
  /** All periods in which the model had an opinion, also those that are not shown. */
  readonly opinions: { readonly answered: number; readonly right: number };
  /** Periods before the first forecast, from which the model learned. */
  readonly learned: number;
  /** The commit and the seed of the study. */
  readonly commit: string;
  readonly seed: number;
}

export interface ForecastPeriod {
  readonly result: number;
  /** Returns; the outer range first promises the most. */
  readonly ranges: readonly { readonly promised: number; readonly low: number; readonly high: number }[];
  /** The chance of a rise, from 0 to 1. */
  readonly rise: { readonly low: number; readonly high: number };
  readonly opinion: "up" | "down" | "none";
}

export interface Coverage {
  readonly regime: "all" | "calm" | "usual" | "stormy";
  readonly promised: number;
  readonly kept: number;
  readonly periods: number;
}

// Asking ----------------------------------------------------------------------------------------

export type Stage = "counted" | "markets" | "rules" | "look-ahead" | "tests" | "luck" | "reading";

export interface Progress {
  /** "counted" comes before any result of the new tries, and `done` is then `LedgerCount.trials`. */
  readonly stage: Stage;
  readonly done: number;
  readonly total: number;
  /** With "luck": the values of `best` that are ready since the last message. */
  readonly values?: Float64Array;
}

export interface Options {
  readonly onProgress?: (progress: Progress) => void;
  /** Aborting rejects the promise with an `EngineError` of the code "cancelled". Tries that were
   * counted by then stay counted, and each of them has its result. */
  readonly signal?: AbortSignal;
}

export type ErrorCode = "cancelled" | "bad-request" | "closed" | "failed";

export interface Engine {
  /** Start a study. Everything about the same question belongs into the same one. */
  openStudy(): Promise<StudyId>;
  count(study: StudyId, market: MarketId): Promise<LedgerCount>;
  /** Make a market. The same world gives the same `id`. */
  makeMarket(world: World, options?: Options): Promise<MarketInfo>;
  truth(market: MarketId): Promise<Truth>;
  /** Read prices. The last 40 % of the bars become the new data. The file never leaves the page. */
  readCsv(file: Blob, name: string, options?: Options): Promise<CsvResult>;
  run(request: RunRequest, options?: Options): Promise<RunResult>;
  race(request: RaceRequest, options?: Options): Promise<RaceResult>;
  luck(request: LuckRequest, options?: Options): Promise<LuckResult>;
  lookAhead(request: LookAheadRequest, options?: Options): Promise<LookAheadReport>;
  audit(request: AuditRequest, options?: Options): Promise<AuditResult>;
  forecast(): Promise<ForecastResult>;
  /** Free the memory of a market. Its tries stay counted, and its new data stay opened. */
  forget(market: MarketId): Promise<void>;
  /** Stop the worker. Everything still running is rejected with "closed". */
  close(): void;
}

export const LIMITS = {
  /** Rules in one request. */
  rules: 1000,
  /** Returns in a made-up market, old and new together. */
  returns: 10_000,
  /** Bars that a rule may look back. */
  lookback: 1000,
  /** Fewer returns give no verdict. The error rates were not measured for less. */
  verdictReturns: 500,
  finalReturns: 100,
  worlds: 1000,
  luckPaths: 100,
  csvBytes: 20_000_000,
  csvRows: 100_000,
  csvLine: 4000,
  csvColumns: 64,
  csvProblems: 20,
  findings: 200,
} as const;
