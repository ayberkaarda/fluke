/** Runs rules in a market. Every one is counted in the ledger before anything is computed. */
import type { Costs, HonestRule, Metrics, Rule } from "./api.ts";
import { type Bars, marksOf, returnsOf } from "./bars.ts";
import { FREE, type Measured, isFree, measured, ratesOf } from "./engine.ts";
import { must } from "./errors.ts";
import type { Ledger, Opening } from "./ledger.ts";
import type { Pulse } from "./pulse.ts";
import { signalsOf } from "./rules.ts";
import { signalKey } from "./sha256.ts";
import { probabilityAbove, recordOf, sharpeRatio } from "./sharpe.ts";

/** Rules that are counted and measured together. */
const BATCH = 8;
/** Returns of all rules together that are kept in memory. */
const MOST_KEPT = 20_000_000;

/** A market with its old and its new data. */
export interface Prices {
  readonly id: string;
  /** The old data. Rules are searched here. */
  readonly search: Bars;
  /** The old and the new data. */
  readonly whole: Bars;
  readonly barsPerYear: number;
}

export const newReturns = ({ search, whole }: Prices): number => whole.close.length - search.close.length;

/** What rules did in the old data, with costs, and the same without. Only `backtest` can make it. */
export class Results {
  readonly prices: Prices;
  readonly rules: readonly Rule[];
  readonly costs: Costs;
  readonly ledger: Ledger;
  readonly trials: readonly string[];
  readonly isNew: readonly boolean[];
  /** With costs, one row for each rule. */
  readonly returns: readonly Float64Array[];
  readonly metrics: readonly Metrics[];
  readonly free: readonly Metrics[];
  readonly #own: undefined;

  private constructor(from: Omit<Results, "withoutCosts">) {
    this.prices = from.prices;
    this.rules = from.rules;
    this.costs = from.costs;
    this.ledger = from.ledger;
    this.trials = from.trials;
    this.isNew = from.isNew;
    this.returns = from.returns;
    this.metrics = from.metrics;
    this.free = from.free;
  }

  /** Whether the engine made this object, and not somebody who copied its shape. */
  static made(results: object): boolean {
    return #own in results;
  }

  /** The run of one rule without costs, computed again. */
  withoutCosts(variant: number): Measured {
    const { search, barsPerYear } = this.prices;
    const signals = signalsOf(this.rules[variant]!)(search.close);
    return measured(signals, returnsOf(search.close), ratesOf(FREE, search.close), barsPerYear);
  }

  static async of(prices: Prices, rules: readonly Rule[], costs: Costs, ledger: Ledger, pulse: Pulse): Promise<Results> {
    const { search, barsPerYear } = prices;
    const bars = returnsOf(search.close);
    must(rules.length * bars.length <= MOST_KEPT, "So many rules over so many bars need too much memory");
    const rates = ratesOf(costs, search.close);
    const none = ratesOf(FREE, search.close);
    const rows = rules.map(signalsOf); // A wrong setting is an error before anything is counted.
    const trials: string[] = [];
    const isNew: boolean[] = [];
    const returns: Float64Array[] = [];
    const metrics: Metrics[] = [];
    const free: Metrics[] = [];
    for (let from = 0; from < rules.length; from += BATCH) {
      const some = rows.slice(from, from + BATCH).map((signals) => signals(search.close));
      const keys = some.map(signalKey);
      isNew.push(...ledger.record(prices.id, keys, () => marksOf(search)));
      pulse.tell("counted", ledger.count(prices.id).trials, ledger.count(prices.id).trials);
      // From here to `measure` nothing waits, so whatever was counted gets its result.
      const paid = some.map((signals) => measured(signals, bars, rates, barsPerYear));
      const gross = some.map((signals) => measured(signals, bars, none, barsPerYear));
      ledger.measure(prices.id, FREE, new Map(keys.map((key, i) => [key, gross[i]!.row])));
      if (!isFree(costs)) ledger.measure(prices.id, costs, new Map(keys.map((key, i) => [key, paid[i]!.row])));
      trials.push(...keys);
      returns.push(...paid.map((one) => one.net));
      metrics.push(...paid.map((one) => one.metrics));
      free.push(...gross.map((one) => one.metrics));
      await pulse.beat("rules", from + some.length, rules.length);
    }
    return new Results({ prices, rules, costs, ledger, trials, isNew, returns, metrics, free });
  }
}

/** What one rule earned in the new data. Only `openFinalPeriod` can make it. */
export class FinalResults {
  readonly opening: Opening;
  readonly trial: string;
  readonly costs: Costs;
  readonly run: Measured;
  /** The p-value, times the number of openings so far. It is 1 if the bars were not new. */
  readonly value: number;
  readonly #own: undefined;

  private constructor(opening: Opening, trial: string, costs: Costs, run: Measured, value: number) {
    this.opening = opening;
    this.trial = trial;
    this.costs = costs;
    this.run = run;
    this.value = value;
  }

  /** Whether the engine made this object, and not somebody who copied its shape. */
  static made(results: object): boolean {
    return #own in results;
  }

  /**
   * Measure a rule after the old data, and note in the ledger that it was done.
   *
   * Python asks a strategy again at every new bar, because it may run any code. The rules of the
   * lab are known, and one that peeks cannot be passed to this function: the type forbids it.
   */
  static open(prices: Prices, rule: HonestRule, costs: Costs, ledger: Ledger): FinalResults {
    must((rule as Rule).peek !== true, "A rule that looks ahead cannot be tested in new data");
    const { search, whole, barsPerYear } = prices;
    const known = search.close.length;
    const trial = signalKey(signalsOf(rule)(search.close));
    const opening = ledger.openFinal(newMarks(prices));
    const run = finalRun(whole, known, rule, costs, barsPerYear);
    let value = 1;
    if (opening.isNew) {
      // Whoever looks several times has several chances.
      if (!Number.isNaN(sharpeRatio(run.net)))
        value = Math.min(1, (1 - probabilityAbove(recordOf(run.net), 0)) * (opening.earlier + 1));
      ledger.closeFinal(opening, prices.id, trial, value);
    }
    return new FinalResults(opening, trial, costs, run, value);
  }
}

/** The marks of the new bars. */
export function newMarks({ search, whole }: Prices): Set<string> {
  const from = search.close.length - 1;
  return marksOf({ time: whole.time.slice(from), close: whole.close.slice(from), volume: whole.volume });
}

/** A rule in the new data. The position of the last old bar is held already and costs nothing. */
export function finalRun(whole: Bars, known: number, rule: HonestRule, costs: Costs, barsPerYear: number): Measured {
  const signals = signalsOf(rule)(whole.close);
  const returns = returnsOf(whole.close);
  const rates = ratesOf(costs, whole.close);
  return measured(
    signals.slice(known - 1), returns.slice(known - 1), rates.slice(known - 1), barsPerYear, signals[known - 2] ?? 0,
  );
}
