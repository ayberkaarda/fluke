/** Answers the questions of api.ts. It runs in the worker, and in Node.js for the tests. */
import {
  type AuditCurves, type AuditRequest, type AuditResult, type CsvResult, type ForecastResult, LIMITS, type LedgerCount,
  type LookAheadReport, type LookAheadRequest, type LuckRequest, type LuckResult, type MarketId, type MarketInfo,
  type Path, type RacePart, type RaceRequest, type RaceResult, type Rule, type RunRequest, type RunResult, type Step,
  type StudyId, type Truth, type World,
} from "./api.ts";
import { FinalResults, type Prices, Results, finalRun, newReturns } from "./backtest.ts";
import { type Bars, part, returnsOf } from "./bars.ts";
import { readTable, shown } from "./csv.ts";
import { FREE, type Measured, capitalOf, checkCosts, isFree, measured, ratesOf } from "./engine.ts";
import { must, whole } from "./errors.ts";
import { type LeakMemory, LeakReport } from "./leakage.ts";
import { Ledger, Notes } from "./ledger.ts";
import { Luck } from "./luck.ts";
import { BARS_PER_YEAR, makeBars } from "./market.ts";
import type { Pulse } from "./pulse.ts";
import { honest, isHonest } from "./rules.ts";
import { sha256 } from "./sha256.ts";
import { recordOf, sharpeRatio } from "./sharpe.ts";
import { Evidence, best, estimateOf, judge } from "./verdict.ts";

/** The part of the bars of a file that stays closed. */
const NEW_SHARE = 0.4;
/** Numbers in the curves of one answer. */
const MOST_NUMBERS = 20_000_000;

interface Kept {
  readonly info: MarketInfo;
  readonly prices: Prices;
  readonly world: World | null;
  readonly luck: Luck;
  readonly leaks: LeakMemory;
}

export class Lab {
  /** Outlives every study and every market. */
  readonly #notes = new Notes();
  readonly #studies = new Map<StudyId, Ledger>();
  readonly #markets = new Map<MarketId, Kept>();
  readonly #forecast: string | null;

  /** `forecast` is the address of the published file. */
  constructor(forecast: string | null = null) {
    this.#forecast = forecast;
  }

  openStudy(): StudyId {
    const id = `study-${String(this.#studies.size + 1)}` as StudyId;
    this.#studies.set(id, new Ledger(this.#notes));
    return id;
  }

  count(study: StudyId, market: MarketId): LedgerCount {
    return this.#study(study).count(this.#market(market).prices);
  }

  makeMarket(world: World): MarketInfo {
    const { weather, seed, searchReturns, finalReturns, signal, volatility = 0.01 } = world;
    const own: World = {
      weather, seed, searchReturns, finalReturns, volatility,
      ...(signal && { signal: { kind: signal.kind, bars: signal.bars, sharpe: signal.sharpe } }),
    };
    const id = `synthetic-${sha256(new TextEncoder().encode(JSON.stringify(own))).slice(0, 16)}` as MarketId;
    const known = this.#markets.get(id);
    if (known) return copyOf(known.info);
    return this.#keep(id, `${weather} ${String(seed)}`, makeBars(own), searchReturns + 1, BARS_PER_YEAR, own, []);
  }

  truth(market: MarketId): Truth {
    const { world } = this.#market(market);
    must(world !== null, "Nobody knows the true answer of a real market");
    const signal = world.signal ?? null;
    return { hasSignal: signal !== null, signal, sharpe: signal?.sharpe ?? 0 };
  }

  async readCsv(content: Uint8Array, name: string, pulse: Pulse): Promise<CsvResult> {
    const reading = await readTable(content, pulse);
    if (reading.kind === "refused") return reading;
    const { bars, barsPerYear, findings } = reading;
    const rows = bars.close.length;
    const fresh = Math.floor(rows * NEW_SHARE);
    const known = fresh < LIMITS.finalReturns ? rows : rows - fresh;
    // The prices make the market, and not how the file is written.
    const id = `file-${keyOf(bars)}` as MarketId;
    const market = this.#keep(id, shown(name), bars, known, barsPerYear, null, findings);
    return { kind: "market", market, rows };
  }

  #keep(
    id: MarketId, name: string, bars: Bars, known: number, barsPerYear: number, world: World | null,
    findings: MarketInfo["findings"],
  ): MarketInfo {
    const kept = this.#markets.get(id);
    const prices = kept?.prices ?? { id, search: part(bars, 0, known), whole: bars, barsPerYear };
    const info: MarketInfo = {
      id,
      source: world ? "synthetic" : "own-file",
      name,
      searchReturns: known - 1,
      finalReturns: newReturns(prices),
      barsPerYear,
      searchTimes: prices.search.time,
      searchCloses: prices.search.close,
      firstTime: bars.time[0]!,
      lastTime: bars.time.at(-1)!,
      findings: findings.slice(0, LIMITS.findings),
      moreFindings: Math.max(0, findings.length - LIMITS.findings),
    };
    this.#markets.set(id, { luck: new Luck(prices, world), leaks: new Map(), ...kept, info, prices, world });
    return copyOf(info);
  }

  async run({ study, market, rules, costs }: RunRequest, pulse: Pulse): Promise<RunResult> {
    const ledger = this.#study(study);
    const { prices } = this.#market(market);
    checkRules(rules, 2 * prices.search.close.length);
    checkCosts(costs);
    const results = await Results.of(prices, rules, costs, ledger, pulse);
    const { search, barsPerYear } = prices;
    const always = new Float64Array(search.close.length).fill(1);
    return {
      rules: rules.map((rule, v) => ({
        rule,
        gross: pathOf(results.withoutCosts(v)),
        net: { metrics: results.metrics[v]!, capital: capitalOf(results.returns[v]!) },
        seenBefore: !results.isNew[v],
      })),
      buyAndHold: pathOf(measured(always, returnsOf(search.close), ratesOf(costs, search.close), barsPerYear)),
      count: ledger.count(prices),
    };
  }

  async race({ study, market, rules, costs, month }: RaceRequest, pulse: Pulse): Promise<RaceResult> {
    const ledger = this.#study(study);
    const { prices } = this.#market(market);
    checkRules(rules, prices.whole.close.length);
    must(rules.every(isHonest), "A rule that looks ahead cannot run in new data");
    checkCosts(costs);
    must(whole(month, 1, LIMITS.lookback), "The length of a month is out of range");
    const { returns } = await Results.of(prices, rules, costs, ledger, pulse);
    const old = racePart(returns, month);
    let fresh = racePart(rules.map(() => new Float64Array(0)), month);
    if (newReturns(prices)) {
      ledger.openFinal(prices);
      const runs: Float64Array[] = [];
      for (const rule of rules) {
        runs.push(finalRun(prices.whole, prices.search.close.length, rule, costs, prices.barsPerYear).net);
        await pulse.beat("rules", runs.length, rules.length);
      }
      fresh = racePart(runs, month);
    }
    return { rules: rules.length, old, fresh, winner: old.ranking[0]!, count: ledger.count(prices) };
  }

  async luck({ market, rules, costs, worlds, period }: LuckRequest, pulse: Pulse): Promise<LuckResult> {
    const { luck, prices, world } = this.#market(market);
    checkRules(rules, 0);
    must(rules.every(isHonest), "Luck needs rules that do not look ahead");
    checkCosts(costs);
    must(whole(worlds, 1, LIMITS.worlds), `The markets are not from 1 to ${String(LIMITS.worlds)}`);
    if (period === "final") {
      must(newReturns(prices) > 0, "The market has no new data");
      must(world !== null || this.#notes.wasOpened(market), "The new data are still closed");
    }
    return luck.of(rules, costs, worlds, period, pulse);
  }

  async lookAhead({ market, rules }: LookAheadRequest, pulse: Pulse): Promise<LookAheadReport> {
    const { prices, leaks } = this.#market(market);
    checkRules(rules, 0);
    return (await LeakReport.of(prices.search, rules, pulse, leaks)).plain;
  }

  async audit({ study, market, rules, costs, openFinal }: AuditRequest, pulse: Pulse): Promise<AuditResult> {
    const ledger = this.#study(study);
    const kept = this.#market(market);
    const { prices } = kept;
    checkRules(rules, prices.search.close.length);
    checkCosts(costs);
    if (isFree(costs)) {
      const verdict = { kind: "no-verdict", reason: "without costs", steps: [] } as const;
      return { verdict, curves: null, lookAhead: null, count: ledger.count(prices) };
    }
    const report = await LeakReport.of(prices.search, rules, pulse, kept.leaks);
    const results = await Results.of(prices, rules, costs, ledger, pulse);
    const evidence = Evidence.of(results, report);
    if (!(evidence instanceof Evidence)) {
      const leak = evidence === "uses bars that were not known yet";
      const { steps, curves } = await this.#refused(results, leak, pulse);
      const verdict = { kind: "no-verdict", reason: evidence, steps } as const;
      return { verdict, curves, lookAhead: report.plain, count: ledger.count(prices) };
    }
    let final: FinalResults | null = null;
    if (openFinal && newReturns(prices) >= LIMITS.finalReturns)
      final = FinalResults.open(prices, evidence.rule, costs, ledger);
    const verdict = await judge(evidence, final, pulse);
    const claimed = pathOf(results.withoutCosts(evidence.chosen));
    const curves = {
      rule: evidence.rule,
      claimed,
      known: { ...claimed, capital: claimed.capital.slice() },
      paid: pathOf({ metrics: results.metrics[evidence.chosen]!, net: results.returns[evidence.chosen]! }),
      fresh: final && pathOf(final.run),
    };
    return { verdict, curves, lookAhead: report.plain, count: ledger.count(prices) };
  }

  /** What can be shown without a verdict. With a leak: what is left without the future. */
  async #refused(results: Results, leak: boolean, pulse: Pulse): Promise<{ steps: Step[]; curves: AuditCurves | null }> {
    const { prices, rules, ledger } = results;
    const chosen = best(results);
    if (chosen < 0) return { steps: [], curves: null };
    const rule = rules[chosen]!;
    const run = results.withoutCosts(chosen);
    const claimed = pathOf(run);
    if (!leak) {
      const paid = pathOf({ metrics: results.metrics[chosen]!, net: results.returns[chosen]! });
      return { steps: [], curves: { rule, claimed, known: pathOf(run), paid, fresh: null } };
    }
    // The same rule at every bar with the bars up to it: that is the rule without its mistake.
    const known = (await Results.of(prices, [honest(rule)], FREE, ledger, pulse)).withoutCosts(0);
    const estimate = (net: Float64Array): Step["after"] =>
      Number.isNaN(sharpeRatio(net)) ? null : estimateOf(recordOf(net), prices.barsPerYear);
    const before = estimate(run.net);
    return {
      steps: before ? [{ name: "look-ahead", before, after: estimate(known.net) }] : [],
      curves: { rule, claimed, known: pathOf(known), paid: null, fresh: null },
    };
  }

  async forecast(): Promise<ForecastResult> {
    if (this.#forecast === null) return { kind: "missing" };
    const answer = await fetch(this.#forecast).catch(() => null);
    if (!answer?.ok) return { kind: "missing" };
    const { readForecast } = await import("./forecast.ts");
    return readForecast(await answer.text());
  }

  forget(market: MarketId): void {
    this.#markets.delete(market);
  }

  #study(id: StudyId): Ledger {
    const ledger = this.#studies.get(id);
    must(ledger !== undefined, "There is no such study");
    return ledger;
  }

  #market(id: MarketId): Kept {
    const market = this.#markets.get(id);
    must(market !== undefined, "There is no such market");
    return market;
  }
}

/** `numbers` is how many values there are for each rule in the answer. */
function checkRules(rules: readonly Rule[], numbers: number): void {
  must(whole(rules.length, 1, LIMITS.rules), `There are not 1 to ${String(LIMITS.rules)} rules`);
  must(rules.length * numbers <= MOST_NUMBERS, "So many rules over so many bars need too much memory");
}

function keyOf({ time, close, volume }: Bars): string {
  const numbers = new Float64Array(3 * time.length);
  [time, close, volume].forEach((row, i) => { numbers.set(row, i * time.length); });
  return sha256(new Uint8Array(numbers.buffer)).slice(0, 16);
}

const pathOf = ({ metrics, net }: Pick<Measured, "metrics" | "net">): Path => ({ metrics, capital: capitalOf(net) });

/** The page gets copies, because what is sent to it is gone here. */
const copyOf = (info: MarketInfo): MarketInfo => ({
  ...info, searchTimes: info.searchTimes.slice(), searchCloses: info.searchCloses.slice(),
});

function racePart(rows: readonly Float64Array[], month: number): RacePart {
  const rules = rows.length;
  const returns = rows[0]!.length;
  const months = Math.floor(returns / month);
  const capital = new Float32Array((returns + 1) * rules);
  const goodMonths = new Uint16Array(rules);
  const last = new Float64Array(rules);
  rows.forEach((row, r) => {
    const path = capitalOf(row);
    for (let t = 0; t <= returns; t++) capital[t * rules + r] = path[t]!;
    for (let m = 1; m <= months; m++) if (path[m * month]! > path[(m - 1) * month]!) goodMonths[r]!++;
    last[r] = path[returns]!;
  });
  const ranking = Uint32Array.from(rows, (_, r) => r).sort((a, b) => last[b]! - last[a]! || a - b);
  return { returns, capital, ranking, months, goodMonths };
}
