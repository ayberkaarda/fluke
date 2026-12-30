/**
 * The verdict, a port of `fluke.honesty.verdict`.
 *
 * `judge` takes `Evidence` only, and `Evidence.of` answers with a reason instead if nobody checked
 * the rules for look-ahead, if they were free, or if their tries are missing in the ledger.
 */
import type { Costs, Estimate, HonestRule, Judgement, Method, MethodName, Reason, Step } from "./api.ts";
import { FinalResults, Results } from "./backtest.ts";
import { groupCount, groupSums } from "./dependence.ts";
import { GROUPS, isFree } from "./engine.ts";
import { LeakReport } from "./leakage.ts";
import type { Kept } from "./ledger.ts";
import { BLOCKS, MIN_VARIANTS, overfittingProbability } from "./overfitting.ts";
import type { Pulse } from "./pulse.ts";
import { Random } from "./random.ts";
import { realityCheck } from "./reality.ts";
import {
  type Record, averageCorrelation, effectiveTrials, expectedMaximum, probabilityAbove, reachOf, recordOf, sharpeRatio,
} from "./sharpe.ts";
import { type Floats, deviation, largest, squared, sum } from "./sums.ts";

const LEVEL = 0.05;
const INTERVAL = 0.9;
const MIN_RETURNS = 500;

export class Evidence {
  readonly results: Results;
  readonly report: LeakReport;
  /** The variant with the highest Sharpe ratio after costs. */
  readonly chosen: number;
  readonly rule: HonestRule;
  /** Without costs. */
  readonly gross: Float64Array;
  readonly #whole: undefined;

  private constructor(results: Results, report: LeakReport, chosen: number, gross: Float64Array) {
    this.results = results;
    this.report = report;
    this.chosen = chosen;
    this.rule = { ...results.rules[chosen]!, peek: false };
    this.gross = gross;
  }

  static made(evidence: object): boolean {
    return #whole in evidence;
  }

  static of(results: Results, report: LeakReport | null): Evidence | Reason {
    if (!Results.made(results)) throw new Error("Results come from the engine only");
    if (report && !LeakReport.made(report)) throw new Error("Look-ahead reports come from the engine only");
    const { prices, rules, costs, trials, returns, ledger } = results;
    if (!report?.covers(prices.search, rules)) return "not checked for look-ahead";
    if (report.outcome === "leak") return "uses bars that were not known yet";
    if (isFree(costs)) return "without costs";
    if (!ledger.knows(prices.id, costs, trials)) return "trials are missing in the ledger";
    if (returns[0]!.length < MIN_RETURNS) return "too few bars";
    const chosen = best(results);
    if (chosen < 0) return "there is no result that could be judged";
    // Slippage follows the moves before a trade, and before the first one there are none.
    if (!(results.metrics[chosen]!.costs > 0)) return "without costs";
    const gross = results.withoutCosts(chosen).net;
    if (Number.isNaN(sharpeRatio(gross))) return "there is no result that could be judged";
    return new Evidence(results, report, chosen, gross);
  }
}

/** The variant with the highest Sharpe ratio after costs, or -1 if none varies. */
export function best({ returns }: Results): number {
  return largest(returns.map(sharpeRatio));
}

export interface LuckTests {
  readonly record: Record;
  readonly effectiveTrials: number;
  readonly expectedMaximum: number;
  /** 1 minus the deflated Sharpe ratio. */
  readonly deflated: number;
  readonly reality: number;
  readonly overfitting: number | null;
}

/** All that a study tried, as far as the tests need it. */
interface Trials {
  readonly sums: readonly Floats[];
  readonly ratios: readonly number[];
  readonly chosen: number;
  /** How many independent trials everything else is worth: other rules, and other markets. */
  readonly others: number;
  /** The number of markets, and of trials without results. */
  readonly chances: number;
}

export async function luckTests(
  returns: readonly Float64Array[], seed: number, pulse: Pulse, study: Trials | null = null,
): Promise<LuckTests> {
  const ratios = returns.map(sharpeRatio);
  const chosen = largest(ratios);
  const sums = returns.map((row) => groupSums(row));
  const trials = study ?? { sums, ratios, chosen, others: 0, chances: 1 };
  const record = recordOf(returns[chosen]!);
  let { count, spread } = worth(sums, ratios);
  if (trials.others) {
    count += trials.others;
    spread = Math.max(spread, 1 / Math.sqrt(record.bars - 1));
  }
  const luck = expectedMaximum(count, spread);
  // Copies would change the ranks without saying anything new.
  const different = distinct(sums).map((i) => returns[i]!);
  const enough = different.length >= MIN_VARIANTS && record.bars >= 2 * BLOCKS;
  const varying = trials.sums.filter((_, i) => !Number.isNaN(trials.ratios[i]));
  const place = trials.ratios.slice(0, trials.chosen).filter((ratio) => !Number.isNaN(ratio)).length;
  const reality = await realityCheck(varying, place, groupCount(returns[chosen]!), seed, pulse);
  return {
    record,
    effectiveTrials: count,
    expectedMaximum: luck,
    deflated: 1 - probabilityAbove(record, luck),
    reality: Math.min(1, reality * trials.chances),
    overfitting: enough ? await overfittingProbability(different, pulse) : null,
  };
}

/** How many independent trials these are worth, and how much their Sharpe ratios differ. */
function worth(sums: readonly Floats[], ratios: readonly number[]): { count: number; spread: number } {
  const places = distinct(sums);
  const varying = places.filter((i) => !Number.isNaN(ratios[i]) && sums[i]!.some((x) => x !== sums[i]![0]));
  if (!varying.length) return { count: places.length, spread: 0 };
  return {
    count: effectiveTrials(places.length, averageCorrelation(varying.map((i) => Float64Array.from(sums[i]!)))),
    spread: varying.length > 1 ? deviation(Float64Array.from(varying, (i) => ratios[i]!)) : 0,
  };
}

/** The first of all variants that are the same, in the order in which they came. The same position
 * in another size is the same, and so are all that never did anything. */
export function distinct(sums: readonly Floats[]): number[] {
  const directions = sums.map((row) => {
    const size = Math.sqrt(sum(squared(row)));
    return Float64Array.from(row, (x) => (size > 0 ? x / size : 0));
  });
  // Copies lie next to each other in the order along any line.
  const random = new Random([0]);
  const line = Float64Array.from({ length: GROUPS }, () => random.normal());
  const along = directions.map((row) => Math.round(row.reduce((total, x, g) => total + x * line[g]!, 0) * 1e5));
  const order = sums.map((_, i) => i).sort((a, b) => along[a]! - along[b]! || a - b);
  const same = (a: Float64Array, b: Float64Array): boolean => a.every((x, g) => Math.abs(x - b[g]!) <= 1e-5);
  return order
    .filter((i, at) => ![1, 2, 3].some((step) => at >= step && same(directions[i]!, directions[order[at - step]!]!)))
    .sort((a, b) => a - b);
}

/** Everything that the ledger knows, seen from the chosen variant. */
function studyOf({ results, chosen }: Evidence): Trials {
  const { ledger, prices, costs, trials } = results;
  const all = ledger.measured(prices, costs);
  const own = all.get(prices.id)!;
  all.delete(prices.id);
  const ratios = ratiosOf(own, results.returns[0]!.length);
  const shown = new Set(trials);
  const rest = own.keys.flatMap((key, i) => (shown.has(key) ? [] : [i]));
  let others = rest.length ? worth(rest.map((i) => own.rows[i]!.subarray(0, GROUPS)), rest.map((i) => ratios[i]!)).count : 0;
  let { missing } = own;
  for (const other of all.values()) {
    others += other.rows.length ? worth(sumsOf(other), ratiosOf(other, 1)).count : 0;
    missing += other.missing;
  }
  return {
    sums: sumsOf(own),
    ratios,
    chosen: own.keys.indexOf(trials[chosen]!),
    others: others + missing,
    chances: 1 + all.size + missing,
  };
}

const sumsOf = (kept: Kept): Float64Array[] => kept.rows.map((row) => Float64Array.from(row.subarray(0, GROUPS)));

function ratiosOf(kept: Kept, bars: number): number[] {
  return sumsOf(kept).map((row, i) => {
    const spread = kept.rows[i]![GROUPS]!;
    return spread > 0 ? sum(row) / bars / spread : NaN;
  });
}

/** Come to a verdict on the best variant. */
export async function judge(evidence: Evidence, final: FinalResults | null, pulse: Pulse, seed = 0): Promise<Judgement> {
  if (!Evidence.made(evidence)) throw new Error("A verdict needs evidence");
  const { results, chosen } = evidence;
  const { prices, costs, ledger, trials } = results;
  const trial = trials[chosen]!;
  const count = ledger.count(prices).trials;
  const tests = await luckTests(results.returns, seed, pulse, studyOf(evidence));
  const year = prices.barsPerYear;
  const methods = [
    method("reality check", tests.reality, true),
    method("deflated Sharpe ratio", tests.deflated, true),
  ];
  if (tests.overfitting !== null) methods.push(method("probability of overfitting", tests.overfitting, false));

  const gross = estimateOf(recordOf(evidence.gross), year);
  const net = estimateOf(tests.record, year);
  const left = estimateOf(tests.record, year, tests.expectedMaximum);
  const steps: Step[] = [
    { name: "look-ahead", before: gross, after: gross },
    { name: "costs", before: gross, after: net },
    { name: "number of trials", before: net, after: left },
  ];
  const opening = final?.opening ?? ledger.openings(prices).at(-1) ?? null;
  if (final) {
    const belongs = final.market === prices.id && final.trial === trial && sameCosts(final.costs, costs);
    if (!FinalResults.made(final) || !belongs || !ledger.holds(final.opening))
      throw new Error("The new data belong to another rule, market, study or cost model");
    const { net: fresh } = final.run;
    const varies = !Number.isNaN(sharpeRatio(fresh));
    // Bars that were known say nothing. What the rule had reached in new ones before still counts.
    const value = final.opening.isNew ? final.value : ledger.worst(prices.id, trial);
    methods.push(method("new data", value, true));
    steps.push({ name: "new data", before: left, after: varies ? estimateOf(recordOf(fresh), year) : null });
  } else if (opening) {
    // Whoever has looked at the new data cannot go on as if there had been none.
    methods.push(method("new data", ledger.worst(prices.id, trial), true));
    steps.push({ name: "new data", before: left, after: null });
  }
  const against = methods.map(({ againstLuck }) => againstLuck);
  const decided = methods.every(({ againstLuck, decides }) => againstLuck || !decides);
  return {
    kind: "judgement",
    conclusion: decided ? "not explained by luck alone" : "consistent with luck",
    rule: evidence.rule,
    variant: chosen,
    methods,
    tooFewForOverfitting: tests.overfitting === null,
    disagreement: against.includes(true) && against.includes(false),
    steps,
    returns: results.returns[0]!.length,
    costs,
    trials: count,
    effectiveTrials: tests.effectiveTrials,
    luckSharpe: tests.expectedMaximum * Math.sqrt(year),
    final: opening && {
      opened: opening.opened, earlier: opening.earlier, known: opening.known, isNew: opening.isNew, now: final !== null,
    },
  };
}

const sameCosts = (a: Costs, b: Costs): boolean =>
  a.fee === b.fee && a.spread === b.spread && a.slippage === b.slippage;

function method(name: MethodName, value: number, decides: boolean): Method {
  return { name, value, threshold: LEVEL, againstLuck: value <= LEVEL, decides };
}

/** Per year, after something was taken off. */
export function estimateOf(record: Record, barsPerYear: number, less = 0): Estimate {
  const reach = reachOf(record, INTERVAL);
  const year = Math.sqrt(barsPerYear);
  const value = record.sharpe - less;
  return { value: value * year, low: (value - reach) * year, high: (value + reach) * year };
}
