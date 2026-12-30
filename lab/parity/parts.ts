/** Answers every question of the golden files with the parts of the browser engine. */
import { FinalResults, type Prices } from "../src/engine/backtest.ts";
import { type Bars, part, returnsOf } from "../src/engine/bars.ts";
import { readTable } from "../src/engine/csv.ts";
import { blockLength, groupCount, groupSums } from "../src/engine/dependence.ts";
import { normal, normalQuantile, studentQuantile } from "../src/engine/distributions.ts";
import { measured, ratesOf } from "../src/engine/engine.ts";
import { LeakReport } from "../src/engine/leakage.ts";
import { Ledger } from "../src/engine/ledger.ts";
import { makeBars, permuted } from "../src/engine/market.ts";
import { Pulse } from "../src/engine/pulse.ts";
import { Random } from "../src/engine/random.ts";
import { signalsOf } from "../src/engine/rules.ts";
import { signalKey } from "../src/engine/sha256.ts";
import { probabilityAbove, reachOf, recordOf } from "../src/engine/sharpe.ts";
import { luckTests } from "../src/engine/verdict.ts";
import { Comparison, type Outcome } from "./compare.ts";
import type { Golden } from "./golden.ts";

const YEAR = 252;
const numbers = (count: number, next: () => number): number[] => Array.from({ length: count }, next);

/** `spoil` changes the bars before anything is computed from them, to show that it is noticed. */
export async function compareParts(golden: Golden, spoil: (bars: Bars) => Bars = (bars) => bars): Promise<Record<string, Outcome>> {
  const pulse = new Pulse();
  const outcomes: Record<string, Outcome> = {};
  const about = async (name: string, compare: (to: Comparison) => Promise<void> | void): Promise<void> => {
    const to = new Comparison();
    await compare(to);
    outcomes[name] = to.outcome;
  };
  // All later answers start from the closes of Python, so that a difference shows where it arises.
  const markets = golden.markets.map(({ world, close }) => {
    const own = makeBars(world);
    const whole = spoil({ ...own, close: Float64Array.from(close) });
    const search = part(whole, 0, world.searchReturns + 1);
    return { id: "market", whole, search, barsPerYear: YEAR } satisfies Prices;
  });

  await about("random", (to) => {
    for (const [i, { seeds, spread, ...one }] of golden.random.entries()) {
      const at = `random[${String(i)}]`;
      const start = (): Random => new Random(seeds);
      let random = start();
      to.exact(`${at}.uniform`, one.uniform, numbers(20, () => random.uniform()));
      random = new Random([seeds[0]!], 3);
      to.exact(`${at}.child`, one.child, numbers(5, () => random.uniform()));
      random = start();
      to.exact(`${at}.below`, one.below, numbers(21, () => random.below(1000)));
      random = start();
      to.exact(`${at}.mixed`, one.mixed, [random.below(3), random.uniform(), random.below(3)]);
      random = start();
      to.near(`${at}.normal`, one.normal, numbers(one.normal.length, () => random.normal()));
      random = start();
      to.near(`${at}.student`, one.student, numbers(one.student.length, () => random.student(4)));
      const order = Int32Array.from({ length: 100 }, (_, n) => n);
      start().shuffle(order);
      to.exact(`${at}.shuffled`, one.shuffled, order);
      for (const [groups, rows] of Object.entries(spread)) {
        random = start();
        for (const row of rows) {
          const boxes = new Float64Array(Number(groups));
          random.spread(Number(groups), boxes);
          to.exact(`${at}.spread`, row, boxes);
        }
      }
    }
  });

  await about("distributions", (to) => {
    const { normal: places, quantile, student } = golden.distributions;
    for (const [x, p] of places) to.near(`normal(${String(x)})`, p, normal(x));
    for (const [p, x] of quantile) to.near(`quantile(${String(p)})`, x, normalQuantile(p));
    for (const [p, n, x] of student) to.near(`student(${String(p)}, ${String(n)})`, x, studentQuantile(p, n));
  });

  await about("markets", (to) => {
    for (const [i, { world, ...market }] of golden.markets.entries()) {
      const at = `markets[${String(i)}]`;
      const { time, close, volume } = makeBars(world);
      to.near(`${at}.close`, market.close, close);
      to.near(`${at}.volume`, market.volume, volume.slice(0, 20));
      to.exact(`${at}.time`, [market.firstTime, market.lastTime], [time[0], time.at(-1)]);
      const old = Float64Array.from(market.close.slice(0, world.searchReturns + 1));
      to.exact(`${at}.shuffled`, market.shuffled, permuted(old, 5).slice(0, 200));
    }
  });

  await about("runs", (to) => {
    for (const [i, run] of golden.runs.entries()) {
      const { close } = markets[run.market]!.search;
      const rates = ratesOf(run.costs, close);
      to.exact(`runs[${String(i)}].rates`, run.rates, rates.slice(0, 60));
      for (const [v, rule] of run.rules.entries()) {
        const at = `runs[${String(i)}].${JSON.stringify(rule)}`;
        const signals = signalsOf(rule)(close);
        to.exact(`${at}.signals`, run.trials[v], signalKey(signals));
        const { metrics, row } = measured(signals, returnsOf(close), rates, YEAR);
        const { totalReturn, annualReturn, maxDrawdown, ...plain } = run.metrics[v]!;
        to.exact(at, plain, metrics);
        to.near(at, { totalReturn, annualReturn, maxDrawdown }, metrics);
        to.exact(`${at}.sums`, [run.firstSums[v], run.deviations[v]], [row[0], row[64]]);
      }
    }
  });

  await about("positions", (to) => {
    for (const { seed, scale, jump, net, metrics, sums } of golden.positions) {
      const at = `positions[${String(seed)}]`;
      const close = markets[3]!.search.close.slice(0, 400).map((x, t) => (jump && t >= 200 ? x * 3 : x));
      const random = new Random([seed]);
      const signals = Float64Array.from({ length: 400 }, () => (random.uniform() * 2 - 1) * scale);
      signals[199] = -1;
      const costs = { fee: 0.001, spread: 0.0004, slippage: 0.1 };
      const found = measured(signals, returnsOf(close), ratesOf(costs, close), YEAR);
      to.exact(`${at}.net`, net, found.net);
      to.exact(`${at}.sums`, sums, found.row);
      const { totalReturn, annualReturn, maxDrawdown, ...plain } = metrics;
      to.exact(at, plain, found.metrics);
      to.near(at, { totalReturn, annualReturn, maxDrawdown }, found.metrics);
    }
  });

  await about("statistics", async (to) => {
    for (const [i, { market, rules, costs, seed, records, ...tests }] of golden.statistics.entries()) {
      const { close } = markets[market]!.search;
      const rates = ratesOf(costs, close);
      const net = rules.map((rule) => measured(signalsOf(rule)(close), returnsOf(close), rates, YEAR).net);
      records.forEach((expected, v) => {
        const at = `statistics[${String(i)}].records[${String(v)}]`;
        const { groupCount: count, groups, ...others } = expected;
        to.exact(`${at}.groupCount`, count, groupCount(net[v]!));
        const own = { blockLength: blockLength(net[v]!), sums: groupSums(net[v]!, 8) };
        if (expected.sharpe === undefined) {
          to.near(at, others, own);
          return;
        }
        const record = recordOf(net[v]!);
        to.exact(`${at}.groups`, groups, record.groups);
        to.near(at, others, { ...own, ...record, above: probabilityAbove(record, 0.02), reach: reachOf(record, 0.9) });
      });
      const found = await luckTests(net, seed, pulse);
      const { reality, overfitting, ...rest } = tests;
      to.exact(`statistics[${String(i)}]`, { reality, overfitting }, found);
      to.near(`statistics[${String(i)}]`, rest, found);
    }
  });

  await about("leaks", async (to) => {
    for (const [i, { market, rules, report }] of golden.leaks.entries()) {
      const found = await LeakReport.of(markets[market]!.search, rules, pulse, new Map());
      to.exact(`leaks[${String(i)}]`, report, found.plain);
    }
  });

  await about("finals", (to) => {
    for (const [i, { market, rule, costs, returns, value }] of golden.finals.entries()) {
      const found = FinalResults.open(markets[market]!, rule, costs, new Ledger());
      to.exact(`finals[${String(i)}].returns`, returns, found.run.net);
      to.near(`finals[${String(i)}].value`, value, found.value);
    }
  });

  await about("files", async (to) => {
    for (const { name, text, wrongLines, times, closes, findings } of golden.files) {
      const found = await readTable(new TextEncoder().encode(text), pulse);
      if (found.kind === "refused")
        to.exact(name, wrongLines, [...new Set(found.problems.map(({ line }) => line))]);
      else {
        to.exact(name, { times, closes }, { times: found.bars.time, closes: found.bars.close });
        to.exact(name, findings, found.findings.map(({ kind, time }) => [kind, time]));
      }
    }
  });
  return outcomes;
}
