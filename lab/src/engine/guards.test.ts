// @vitest-environment node
/** Attempts to get a verdict, a look at new data or a wrong message that nobody should get. */
import { expect, test } from "vitest";
import type { AuditRequest, Costs, HonestRule, Judgement, MarketInfo, World } from "./api.ts";
import { FinalResults, type Prices, Results } from "./backtest.ts";
import { part, returnsOf } from "./bars.ts";
import { type Reading, readTable, timeOf } from "./csv.ts";
import { FREE, capitalOf, measured, ratesOf } from "./engine.ts";
import { readForecast } from "./forecast.ts";
import { Lab } from "./lab.ts";
import { LeakReport } from "./leakage.ts";
import { Ledger } from "./ledger.ts";
import { makeBars, permuted } from "./market.ts";
import { Pulse } from "./pulse.ts";
import { signalsOf } from "./rules.ts";
import { Evidence, judge } from "./verdict.ts";

const pulse = new Pulse();
const COSTS: Costs = { fee: 0.001, spread: 0.0004, slippage: 0.1 };
const CHEAP: Costs = { fee: 0.0002, spread: 0.0002, slippage: 0 };
const WALK: World = { weather: "random-walk", seed: 0, searchReturns: 756, finalReturns: 504 };
const coins = (count: number): HonestRule[] =>
  Array.from({ length: count }, (_, coin) => ({ family: "coin-flips", hold: 21, seed: 1, coin }));
const momentum = (bars: number): HonestRule => ({ family: "momentum", bars });
const encode = (text: string): Uint8Array => new TextEncoder().encode(text);
const day = (t: number): string => new Date(Date.UTC(2020, 0, 1 + t)).toISOString().slice(0, 10);
const fileOf = (closes: ArrayLike<number>, more = ""): Uint8Array =>
  encode(`date,close\n${Array.from(closes, (x, t) => `${day(t)},${String(x)}\n`).join("")}${more}`);

async function open(lab: Lab, content: Uint8Array, name = "own.csv"): Promise<MarketInfo> {
  const read = await lab.readCsv(content, name, pulse);
  if (read.kind === "refused") throw new Error(JSON.stringify(read.problems));
  return read.market;
}
const ask = async (lab: Lab, request: Omit<AuditRequest, "study"> & Partial<AuditRequest>) =>
  lab.audit({ study: lab.openStudy(), ...request }, pulse);

/** Rises, falls for some bars and then triples at once, which ruins whoever is short. */
function tripled(): number[] {
  const wave = (t: number): number => 0.004 * Math.sin(t * 1.7);
  const closes = [100];
  for (let t = 1; t <= 1000; t++) {
    const change = t < 560 ? 0.018 + wave(t) : t < 575 ? -0.01 : t === 575 ? 2 : 0.004 + wave(t);
    closes.push(closes[t - 1]! * (1 + change));
  }
  return closes;
}

test("who lost everything in the old data earns nothing in the new", async () => {
  const lab = new Lab();
  const market = await open(lab, fileOf(tripled()));
  const costs = { fee: 0.001, spread: 0.0004, slippage: 0 };
  const { verdict, curves } = await ask(lab, { market: market.id, rules: [momentum(10)], costs, openFinal: true });
  expect(curves!.paid!.metrics.ruined).toBe(true);
  expect(new Set(curves!.fresh!.capital)).toEqual(new Set([1]));
  expect(curves!.fresh!.metrics).toMatchObject({ ruined: true, totalReturn: 0, costs: 0 });
  expect((verdict as Judgement).methods.find(({ name }) => name === "new data")!.value).toBe(1);
  expect((verdict as Judgement).conclusion).toBe("consistent with luck");
  const { fresh } = await lab.race({ study: lab.openStudy(), market: market.id, rules: [momentum(10)], costs, month: 21 }, pulse);
  expect(new Set(fresh.capital)).toEqual(new Set([1]));
  // In markets without a signal it is the same.
  const all = { fee: 0.5, spread: 0, slippage: 0 };
  const { single } = await lab.luck({ market: market.id, rules: [momentum(1)], costs: all, worlds: 5, period: "final" }, pulse);
  expect(Array.from(single)).toEqual([0, 0, 0, 0, 0]);
});

test("a race counts for every later verdict in the same bars, whatever study asks", async () => {
  const lab = new Lab();
  const { id: market } = lab.makeMarket(WALK);
  const rules = coins(1000);
  const { winner } = await lab.race({ study: lab.openStudy(), market, rules, costs: CHEAP, month: 21 }, pulse);
  const { verdict, count } = await ask(lab, { market, rules: [rules[winner]!], costs: CHEAP, openFinal: true });
  const { trials, final, conclusion, methods } = verdict as Judgement;
  expect(trials).toBe(1000);
  expect(count).toEqual({ trials: 1000, inMarket: 1000, finalOpenings: 2 });
  expect(final).toMatchObject({ isNew: false, known: 1, earlier: 1 });
  expect(methods.find(({ name }) => name === "new data")!.value).toBe(1);
  expect(conclusion).toBe("consistent with luck");
  // Nor can it be left out, and forgetting the market forgets nothing else.
  lab.forget(market);
  lab.makeMarket(WALK);
  const silent = await ask(lab, { market, rules: [rules[winner]!], costs: CHEAP, openFinal: false });
  expect((silent.verdict as Judgement).methods.at(-1)).toMatchObject({ name: "new data", value: 1 });
});

test("the same bars are the same data under another name, in another file or with another end", async () => {
  const { close } = makeBars({ ...WALK, seed: 5 });
  for (const other of [
    fileOf(close, "\n\n"),
    fileOf(close.map((x) => x * 2)),
    fileOf(close.slice(0, 1100)),
    encode(`date,close,volume\n${Array.from(close, (x, t) => `${day(t)},${String(x)},${String(t)}\n`).join("")}`),
  ]) {
    const lab = new Lab();
    const first = await open(lab, fileOf(close));
    await ask(lab, { market: first.id, rules: coins(40), costs: COSTS, openFinal: true });
    const second = await open(lab, other, "copy.csv");
    const study = lab.openStudy();
    expect(lab.count(study, second.id)).toEqual({ trials: 40, inMarket: 40, finalOpenings: 1 });
    const { verdict } = await ask(lab, { study, market: second.id, rules: [momentum(3)], costs: COSTS, openFinal: true });
    expect(verdict).toMatchObject({ trials: 41, final: { isNew: false, earlier: 1 } });
  }
});

test("other bars are another question, unless the same study asks it", async () => {
  const lab = new Lab();
  const [one, other] = [lab.makeMarket(WALK), lab.makeMarket({ ...WALK, seed: 1 })];
  const study = lab.openStudy();
  await ask(lab, { study, market: one.id, rules: coins(30), costs: COSTS, openFinal: true });
  const apart = await ask(lab, { market: other.id, rules: [momentum(3)], costs: COSTS, openFinal: false });
  expect(apart.verdict).toMatchObject({ trials: 1, final: null });
  const same = await ask(lab, { study, market: other.id, rules: [momentum(3)], costs: COSTS, openFinal: true });
  expect(same.verdict).toMatchObject({ trials: 31, final: { earlier: 1, isNew: true } });
});

const pricesOf = (world: World): Prices => {
  const whole = makeBars(world);
  return { id: JSON.stringify(world), whole, search: part(whole, 0, world.searchReturns + 1), barsPerYear: 252 };
};

test("evidence and new data have to come from the engine and belong together", async () => {
  const [prices, other] = [pricesOf(WALK), pricesOf({ ...WALK, seed: 1 })];
  const ledger = new Ledger();
  const rules = [coins(1)[0]!];
  const results = await Results.of(prices, rules, COSTS, ledger, pulse);
  const report = await LeakReport.of(prices.search, rules, pulse, new Map());
  const alike = { covers: () => true, outcome: "nothing-found", plain: {} } as unknown as LeakReport;
  expect(() => Evidence.of(results, alike)).toThrow("from the engine only");
  const evidence = Evidence.of(results, report) as Evidence;
  const finals: [string, FinalResults][] = [
    ["another market", FinalResults.open(other, rules[0]!, COSTS, ledger)],
    ["other costs", FinalResults.open(prices, rules[0]!, CHEAP, ledger)],
    ["another rule", FinalResults.open(prices, momentum(3), COSTS, ledger)],
    ["another study", FinalResults.open(prices, rules[0]!, COSTS, new Ledger())],
  ];
  for (const [name, final] of finals) await expect(judge(evidence, final, pulse), name).rejects.toThrow("belong to another");
  const own = FinalResults.open(prices, rules[0]!, COSTS, ledger);
  await expect(judge(evidence, own, pulse)).resolves.toMatchObject({ kind: "judgement" });
  const short = pricesOf({ ...WALK, finalReturns: 99 });
  const before = ledger.count(short);
  expect(() => FinalResults.open(short, rules[0]!, COSTS, ledger)).toThrow("at least 100");
  expect(ledger.count(short)).toEqual(before);
});

test("without its tries in the ledger a result is no evidence", async () => {
  const prices = pricesOf(WALK);
  const ledger = new Ledger();
  const results = await Results.of(prices, [momentum(3)], COSTS, ledger, pulse);
  const report = await LeakReport.of(prices.search, [momentum(3)], pulse, new Map());
  expect(Evidence.of(results, report)).toBeInstanceOf(Evidence);
  ledger.knows = () => false;
  expect(Evidence.of(results, report)).toBe("trials are missing in the ledger");
  expect(new Ledger().knows(prices.id, COSTS, results.trials)).toBe(false);
  expect(ledger.count(prices).trials).toBe(1);
});

test("every curve has the costs that its name says", async () => {
  const lab = new Lab();
  const market = lab.makeMarket(WALK);
  const study = lab.openStudy();
  const rules = [momentum(3), momentum(10), momentum(40)];
  const { close } = makeBars(WALK);
  const old = close.slice(0, 757);
  const run = (rule: HonestRule | null, costs: Costs, closes = close, from = 0) => {
    const signals = rule ? signalsOf(rule)(closes) : new Float64Array(closes.length).fill(1);
    return measured(signals, returnsOf(closes), ratesOf(costs, closes), 252, from);
  };
  const { rules: runs, buyAndHold } = await lab.run({ study, market: market.id, rules, costs: COSTS }, pulse);
  rules.forEach((rule, r) => {
    for (const [path, costs] of [[runs[r]!.gross, FREE], [runs[r]!.net, COSTS]] as const) {
      expect(path.metrics).toEqual(run(rule, costs, old).metrics);
      expect(path.capital).toEqual(capitalOf(run(rule, costs, old).net));
    }
  });
  expect(buyAndHold.capital).toEqual(capitalOf(run(null, COSTS, old).net));
  expect(buyAndHold.metrics.costs).toBeGreaterThan(0);

  const { curves, verdict } = await ask(lab, { study, market: market.id, rules, costs: COSTS, openFinal: true });
  const { variant } = verdict as Judgement;
  expect(curves!.claimed).toEqual(runs[variant]!.gross);
  expect(curves!.known).toEqual(runs[variant]!.gross);
  expect(curves!.paid).toEqual(runs[variant]!.net);
  expect(curves!.fresh!.capital).toEqual(capitalOf(run(rules[variant]!, COSTS, close, 756).net));

  const race = await lab.race({ study, market: market.id, rules, costs: COSTS, month: 21 }, pulse);
  for (const [half, closes, from] of [[race.old, old, 0], [race.fresh, close, 756]] as const) {
    const capital = rules.map((rule) => capitalOf(run(rule, COSTS, closes, from).net));
    expect(half.capital).toEqual(Float32Array.from({ length: half.capital.length }, (_, i) => capital[i % 3]![Math.floor(i / 3)]!));
    expect(half.months).toBe(Math.floor(half.returns / 21));
    expect(Array.from(half.goodMonths)).toEqual(
      capital.map((path) => Array.from({ length: half.months }, (_, m) => path[(m + 1) * 21]! > path[m * 21]!).filter(Boolean).length),
    );
    expect(Array.from(half.ranking)).toEqual([0, 1, 2].sort((a, b) => capital[b]!.at(-1)! - capital[a]!.at(-1)!));
  }
});

test("luck pays the costs, and its band holds 90 of 100 markets", async () => {
  const lab = new Lab();
  const { close } = makeBars({ ...WALK, seed: 8 });
  const market = await open(lab, fileOf(close));
  const old = market.searchCloses;
  const rule = momentum(4);
  const found = await lab.luck({ market: market.id, rules: [rule], costs: COSTS, worlds: 100, period: "search" }, pulse);
  const runs = Array.from({ length: 100 }, (_, w) => {
    const other = permuted(old, w);
    return capitalOf(measured(signalsOf(rule)(other), returnsOf(other), ratesOf(COSTS, other), 252).net);
  });
  runs.forEach((path, w) => { expect(found.single[w]! + 1).toBeCloseTo(path.at(-1)!, 10); });
  const { at, low, high } = found.band;
  at.forEach((t, i) => {
    const sorted = runs.map((path) => path[t]!).sort((a, b) => a - b);
    expect(low[i]).toBeCloseTo(sorted[5]!, 10);
    expect(high[i]).toBeCloseTo(sorted[94]!, 10);
  });
});

test("the markets of luck are none that a seed can make", async () => {
  const lab = new Lab();
  for (const seed of [2 ** 40, 2 ** 40 + 1, 0]) {
    const world: World = { ...WALK, weather: "clusters", seed };
    const { id: market } = lab.makeMarket(world);
    const { best } = await lab.luck({ market, rules: [momentum(5)], costs: FREE, worlds: 2, period: "final" }, pulse);
    const { fresh } = await lab.race({ study: lab.openStudy(), market, rules: [momentum(5)], costs: FREE, month: 21 }, pulse);
    for (const value of best) expect(Math.abs(value + 1 - fresh.capital.at(-1)!)).toBeGreaterThan(1e-6);
  }
});

const refusals = (found: Reading) =>
  found.kind === "refused" ? [found.problems.map(({ line, code }) => [line, code]), found.more] : [];

test("an unreadable time does not turn a file around", async () => {
  const rows = Array.from({ length: 28 }, (_, i) => `2024-01-${String(28 - i).padStart(2, "0")},5\n`).join("");
  expect(refusals(await readTable(encode(`date,close\n${rows}oops,5\n`), pulse))).toEqual([[[30, "not-a-time"]], 0]);
  expect(refusals(await readTable(encode(`date,close\noops,5\n${rows}`), pulse))).toEqual([[[2, "not-a-time"]], 0]);
});

test("reading empty lines can be stopped", async () => {
  const beats: number[] = [];
  const own = new Pulse(() => {
    beats.push(1);
    own.stop();
  });
  await expect(readTable(encode(`date,close\n${"\n".repeat(19_000_000)}`), own)).rejects.toMatchObject({ code: "cancelled" });
  expect(beats).toHaveLength(1);
});

test("times are read as in Python", () => {
  for (const micros of [1000000000000999, 1704067200000001, 1999999999999999, 1234567890123457])
    expect(timeOf(String(micros))).toBe(micros / 1000);
  for (const bad of ["2024-01-01T1000:00", "2024-01-01T10:0000", "0001-01-01T00:30+01:00", "9999-12-31T23:30-01:00"])
    expect(timeOf(bad), bad).toBeNaN();
  const ten = Date.UTC(2024, 0, 1, 10);
  for (const good of ["2024-01-01T10", "2024-01-01T1000", "20240101T100000", "2024-01-01 10:00:00.000", "2024-01-01T1200+0200"])
    expect(timeOf(good), good).toBe(ten);
});

const FORECAST = {
  version: 1, unit: "week", first: 700, commit: "abc", seed: 1, always_up: { answered: 10, right: 5 },
  opinions: { answered: 4, right: 3 }, learned: 700,
  periods: [{ result: 0.01, ranges: [{ promised: 0.9, low: -0.1, high: 0.1 }], rise: { low: 0.4, high: 0.6 }, opinion: "none" }],
  coverage: [{ regime: "all", promised: 0.9, kept: 9, periods: 10 }],
  abstention: [{ answered: 5, right: 3 }],
};

test("a forecast that contradicts itself is refused, and one of another version is missing", async () => {
  const read = (more: object) => readForecast(JSON.stringify({ ...FORECAST, ...more })).kind;
  const [period] = FORECAST.periods;
  expect(read({})).toBe("forecast");
  expect(read({ periods: [{ ...period, ranges: [{ promised: 0.9, low: 1, high: -1 }] }] })).toBe("unreadable");
  expect(read({ periods: [{ ...period, rise: { low: 0.9, high: 0.1 } }] })).toBe("unreadable");
  expect(read({ always_up: { answered: 1, right: 5 } })).toBe("unreadable");
  expect(read({ opinions: { answered: 1, right: 5 } })).toBe("unreadable");
  expect(read({ abstention: [{ answered: 1, right: 5 }] })).toBe("unreadable");
  expect(read({ coverage: [{ ...FORECAST.coverage[0], kept: 90 }] })).toBe("unreadable");
  expect(read({ version: 2 })).toBe("missing");
  expect(readForecast("{}").kind).toBe("unreadable");
  expect(await new Lab("http://127.0.0.1:1/forecast.json").forecast()).toEqual({ kind: "missing" });
});
