// @vitest-environment node
import { createHash } from "node:crypto";
import { expect, test } from "vitest";
import type {
  AuditRequest, Costs, HonestRule, Judgement, MarketInfo, PeekingRule, Progress, Rule, StudyId, World,
} from "./api.ts";
import { FinalResults, Results } from "./backtest.ts";
import { returnsOf } from "./bars.ts";
import { FREE, finalCapital, measured, ratesOf } from "./engine.ts";
import { EngineError } from "./errors.ts";
import { Lab } from "./lab.ts";
import { LeakReport } from "./leakage.ts";
import { Ledger } from "./ledger.ts";
import { closesOf } from "./market.ts";
import { Pulse } from "./pulse.ts";
import { Random } from "./random.ts";
import { plainReversal, ruleKey, signalsOf } from "./rules.ts";
import { sha256 } from "./sha256.ts";
import { Evidence, judge } from "./verdict.ts";

const WORLD: World = { weather: "clusters", seed: 11, searchReturns: 600, finalReturns: 200 };
const COSTS: Costs = { fee: 0.001, spread: 0.0004, slippage: 0.1 };
const MOMENTUM: HonestRule[] = Array.from({ length: 12 }, (_, i) => ({ family: "momentum", bars: i + 1 }));
const PEEK: PeekingRule = { family: "crossings", short: 3, long: 40, peek: true };
const HONEST: HonestRule = { family: "crossings", short: 3, long: 40 };

function start(world = WORLD): { lab: Lab; study: StudyId; market: MarketInfo } {
  const lab = new Lab();
  return { lab, study: lab.openStudy(), market: lab.makeMarket(world) };
}
const pulse = new Pulse();
const audit = (lab: Lab, study: StudyId, market: MarketInfo, more: Partial<AuditRequest> = {}) =>
  lab.audit({ study, market: market.id, rules: MOMENTUM, costs: COSTS, openFinal: false, ...more }, pulse);
const prices = (seed: number, count = 700) => {
  const { close } = closesOf({ ...WORLD, seed, searchReturns: count - 1, finalReturns: 0 });
  return { id: `m${String(seed)}`, search: barsOf(close), whole: barsOf(close), barsPerYear: 252 };
};
const barsOf = (close: Float64Array) => ({
  time: Float64Array.from(close, (_, t) => t * 86_400_000), close, volume: close.map(() => NaN),
});

test("a signal earns the return of the next bar and of no other", () => {
  const close = Float64Array.of(100, 110, 99, 198);
  const run = measured(Float64Array.of(1, 0, -0.5, 1), returnsOf(close), ratesOf(FREE, close), 252);
  expect(Array.from(run.net, (x) => x + 0)).toEqual([110 / 100 - 1, 0, -0.5]);
});

test("nothing is handed out about the new data or the true answer before it is asked for", () => {
  const { lab, market } = start({ ...WORLD, signal: { kind: "momentum", bars: 3, sharpe: 2 } });
  expect(market.searchCloses).toHaveLength(601);
  expect(market.finalReturns).toBe(200);
  expect(JSON.stringify(market)).not.toMatch(/sharpe|momentum/);
  expect(lab.truth(market.id)).toEqual({
    hasSignal: true, sharpe: 2, signal: { kind: "momentum", bars: 3, sharpe: 2 },
  });
});

test("a try is counted before its result, and the same try only once", async () => {
  const { lab, study, market } = start();
  const seen: Progress[] = [];
  const request = { study, market: market.id, rules: MOMENTUM.slice(0, 3), costs: COSTS };
  const { rules, count } = await lab.run(request, new Pulse((progress) => seen.push(progress)));
  expect(seen[0]).toEqual({ stage: "counted", done: 3, total: 3 });
  expect(count).toEqual({ trials: 3, inMarket: 3, finalOpenings: 0 });
  expect(rules.map(({ seenBefore }) => seenBefore)).toEqual([false, false, false]);
  const again = await lab.run({ ...request, rules: MOMENTUM.slice(2, 4) }, pulse);
  expect(again.count.trials).toBe(4);
  expect(again.rules.map(({ seenBefore }) => seenBefore)).toEqual([true, false]);
  expect(() => { new Ledger().measure("m", COSTS, new Map([["x", new Float64Array(65)]])); }).toThrow("counted");
});

test("work that is cancelled leaves no try without its result", async () => {
  const ledger = new Ledger();
  const own = new Pulse(({ done }) => {
    if (done >= 200) own.stop();
  });
  const rules = Array.from({ length: 1000 }, (_, coin): HonestRule => ({ family: "coin-flips", hold: 1, seed: 1, coin }));
  const market = prices(1, 9000);
  await expect(Results.of(market, rules, COSTS, ledger, own)).rejects.toMatchObject({ code: "cancelled" });
  const { trials } = ledger.count(market);
  expect(trials).toBeGreaterThanOrEqual(200);
  expect(trials).toBeLessThan(1000);
  expect(ledger.measured(market, COSTS).get("m1")!.missing).toBe(0);
});

test("there is no verdict without costs, and nothing is counted for it", async () => {
  const { lab, study, market } = start();
  const { verdict, count } = await audit(lab, study, market, { costs: FREE });
  expect(verdict).toEqual({ kind: "no-verdict", reason: "without costs", steps: [] });
  expect(count.trials).toBe(0);
  // Slippage alone costs nothing at the first bar, so a rule that never trades again was free.
  const always: HonestRule = { family: "coin-flips", hold: 1000, seed: 1, coin: 0 };
  const slip = await audit(lab, study, market, { rules: [always], costs: { fee: 0, spread: 0, slippage: 1 } });
  expect(slip.verdict).toMatchObject({ kind: "no-verdict", reason: "without costs" });
});

test("evidence needs a look-ahead check of these rules in this market", async () => {
  const [one, other] = [prices(1), prices(2)];
  const results = await Results.of(one, MOMENTUM, COSTS, new Ledger(), pulse);
  const check = (bars = one.search, rules: Rule[] = MOMENTUM) => LeakReport.of(bars, rules, pulse, new Map());
  expect(Evidence.of(results, null)).toBe("not checked for look-ahead");
  expect(Evidence.of(results, await check(other.search))).toBe("not checked for look-ahead");
  expect(Evidence.of(results, await check(one.search, MOMENTUM.slice(1)))).toBe("not checked for look-ahead");
  expect(Evidence.of(results, await check())).toBeInstanceOf(Evidence);
});

/* eslint-disable @typescript-eslint/no-unsafe-class-instance-assignment, @typescript-eslint/no-misused-spread --
   This test is about objects that only look like the ones of the engine. */
test("the types and the engine refuse a verdict on anything but evidence", async () => {
  const results = await Results.of(prices(1), MOMENTUM, COSTS, new Ledger(), pulse);
  const report = await LeakReport.of(results.prices.search, MOMENTUM, pulse, new Map());
  const alike = { results, report, chosen: 0, rule: HONEST, gross: results.returns[0]! };
  // @ts-expect-error Results are no evidence.
  await expect(judge(results, null, pulse)).rejects.toThrow("needs evidence");
  // @ts-expect-error An object that looks like evidence is none.
  await expect(judge(alike, null, pulse)).rejects.toThrow("needs evidence");
  // @ts-expect-error Nor can results be written by hand.
  expect(() => Evidence.of({ ...results }, report)).toThrow("from the engine only");
  // @ts-expect-error A rule that peeks cannot enter the new data.
  expect(() => FinalResults.open(prices(1), PEEK, COSTS, new Ledger())).toThrow("looks ahead");
  // @ts-expect-error A coin reads no prices.
  const coin: Rule = { family: "coin-flips", hold: 1, seed: 1, coin: 1, peek: true };
  expect(() => signalsOf(coin)).toThrow("cannot peek");
});
/* eslint-enable */

test("a rule that peeks gets no verdict, and shows what is left of it", async () => {
  const { lab, study, market } = start();
  const { verdict, curves, lookAhead, count } = await audit(lab, study, market, { rules: [PEEK], openFinal: true });
  expect(verdict).toMatchObject({ kind: "no-verdict", reason: "uses bars that were not known yet" });
  expect(lookAhead!.outcome).toBe("leak");
  expect(count).toEqual({ trials: 2, inMarket: 2, finalOpenings: 0 });
  expect(curves!.known.capital.at(-1)).toBeLessThan(curves!.claimed.capital.at(-1)!);
  // The rule without the mistake is what the peeking rule gives with only the bars up to each one.
  const signals = signalsOf(PEEK);
  const barByBar = Float64Array.from(market.searchCloses, (_, t) => signals(market.searchCloses.slice(0, t + 1))[t]!);
  expect(barByBar).toEqual(signalsOf(HONEST)(market.searchCloses));
});

test("new data are new once, and an opening is not forgotten", async () => {
  const { lab, study, market } = start();
  const first = (await audit(lab, study, market, { openFinal: true })).verdict as Judgement;
  expect(first.final).toMatchObject({ earlier: 0, known: 0, isNew: true, now: true });
  const second = (await audit(lab, study, market, { openFinal: true })).verdict as Judgement;
  expect(second.final).toMatchObject({ earlier: 1, known: 1, isNew: false, now: true });
  const value = ({ methods }: Judgement): number => methods.find(({ name }) => name === "new data")!.value;
  expect(value(second)).toBe(value(first));
  const third = (await audit(lab, study, market, { rules: [HONEST] })).verdict as Judgement;
  expect(third.final).toMatchObject({ now: false });
  expect(value(third)).toBe(1);
  expect(third.conclusion).toBe("consistent with luck");
});

test("the race holds the results of every rule and opens the new data", async () => {
  const { lab, study, market } = start();
  const rules: HonestRule[] = Array.from({ length: 30 }, (_, coin) => ({ family: "coin-flips", hold: 21, seed: 3, coin }));
  const { old, fresh, winner, count } = await lab.race({ study, market: market.id, rules, costs: COSTS, month: 21 }, pulse);
  expect(count).toEqual({ trials: 30, inMarket: 30, finalOpenings: 1 });
  expect(old.capital).toHaveLength(601 * 30);
  expect(fresh.capital).toHaveLength(201 * 30);
  const ends = old.capital.slice(600 * 30);
  expect(ends[winner]).toBe(Math.max(...ends));
  const { rules: alone } = await lab.run({ study, market: market.id, rules: [rules[winner]!], costs: COSTS }, pulse);
  expect(ends[winner]).toBeCloseTo(alone[0]!.net.metrics.totalReturn + 1, 6);
  expect(old.months).toBe(28);
});

test("luck is the best of the tries in markets without the signal", async () => {
  const { lab, market } = start({ ...WORLD, signal: { kind: "momentum", bars: 2, sharpe: 6 } });
  const ask = (rules: HonestRule[], worlds = 200, period: "search" | "final" = "search") =>
    lab.luck({ market: market.id, rules, costs: FREE, worlds, period }, pulse);
  const one = await ask([MOMENTUM[1]!]);
  expect(one.best).toEqual(one.single);
  expect(Math.abs(one.best.reduce((a, b) => a + b) / 200)).toBeLessThan(0.05);
  const many = await ask([MOMENTUM[1]!, ...MOMENTUM]);
  expect(many.single).toEqual(one.single);
  expect(many.best.every((value, w) => value >= one.best[w]!)).toBe(true);
  // What is remembered from earlier questions is the same as what is computed at once.
  const fresh = await start({ ...WORLD, signal: { kind: "momentum", bars: 2, sharpe: 6 } })
    .lab.luck({ market: market.id, rules: [MOMENTUM[1]!, ...MOMENTUM], costs: FREE, worlds: 200, period: "search" }, pulse);
  expect(many).toEqual(fresh);
  expect(many.band.at.at(-1)).toBe(600);
  expect(many.paths).toHaveLength(100 * many.band.at.length);
  expect((await ask([HONEST], 20, "final")).band.at.at(-1)).toBe(200);
});

test("the new data of a file stay closed until they are opened", async () => {
  const lab = new Lab();
  const { close } = closesOf({ ...WORLD, seed: 5, searchReturns: 1000, finalReturns: 0 });
  const lines = Array.from(close, (x, t) => `${new Date(Date.UTC(2010, 0, 1 + t)).toISOString().slice(0, 10)},${String(x)}`);
  const read = await lab.readCsv(new TextEncoder().encode(["date,close", ...lines].join("\n")), "mine.csv", pulse);
  if (read.kind !== "market") throw new Error("refused");
  const { market } = read;
  expect([market.searchReturns, market.finalReturns, read.rows]).toEqual([600, 400, 1001]);
  const ask = { market: market.id, rules: [HONEST], costs: COSTS, worlds: 10, period: "final" as const };
  await expect(lab.luck(ask, pulse)).rejects.toThrow("still closed");
  expect(() => lab.truth(market.id)).toThrow(EngineError);
  const study = lab.openStudy();
  const { verdict } = await audit(lab, study, market, { openFinal: true });
  expect(verdict.kind).toBe("judgement");
  expect((await lab.luck(ask, pulse)).source).toBe("shuffled-changes");
});

test.each<[string, (lab: Lab, study: StudyId, market: MarketInfo) => unknown]>([
  ["a missing market", (lab, study) => lab.run({ study, market: "x" as MarketInfo["id"], rules: [HONEST], costs: COSTS }, pulse)],
  ["no rules", (lab, study, market) => audit(lab, study, market, { rules: [] })],
  ["a cost that is no number", (lab, study, market) => audit(lab, study, market, { costs: { ...COSTS, fee: NaN } })],
  ["means the wrong way round", (lab, study, market) => audit(lab, study, market, { rules: [{ family: "crossings", short: 9, long: 3 }] })],
  ["a window of half a bar", (lab, study, market) => audit(lab, study, market, { rules: [{ family: "breakouts", bars: 1.5 }] })],
  ["a peeking rule in a race", (lab, study, market) =>
    lab.race({ study, market: market.id, rules: [PEEK as Rule as HonestRule], costs: COSTS, month: 21 }, pulse)],
  ["too wild a world", (lab) => Promise.resolve().then(() => lab.makeMarket({ ...WORLD, volatility: 0.03 }))],
])("%s is refused before anything is counted", async (_, ask) => {
  const { lab, study, market } = start();
  await expect(ask(lab, study, market)).rejects.toMatchObject({ code: "bad-request" });
  expect(lab.count(study, market.id).trials).toBe(0);
});

test("the quick band and the quick breakouts are the plain ones", () => {
  const random = new Random([99]);
  for (let round = 0; round < 150; round++) {
    const n = 300;
    const close = new Float64Array(n);
    close[0] = 100;
    // Stretches without any move, steps of one size, and jumps that leave large sums behind.
    const kind = round % 3;
    for (let t = 1; t < n; t++) {
      const still = kind === 0 && random.uniform() < 0.7;
      const jump = kind === 2 && random.uniform() < 0.02 ? (random.uniform() < 0.5 ? 300 : 1 / 300) : 1;
      const step = kind === 1 ? (random.below(3) - 1) * 0.25 : close[t - 1]! * 0.01 * random.normal();
      close[t] = still ? close[t - 1]! : Math.max((close[t - 1]! + step) * jump, 1e-9);
    }
    const window = 2 + random.below(40);
    const width = [0.5, 1, 1.5, 2][random.below(4)]!;
    const plain = new Float64Array(n);
    for (let t = window - 1; t < n; t++) plain[t] = plainReversal(close, t, window, width, plain[t - 1] ?? 0);
    expect(signalsOf({ family: "band-reversal", bars: window, width })(close)).toEqual(plain);
    const side = new Float64Array(n);
    for (let t = window; t < n; t++) {
      const before = close.slice(t - window, t);
      side[t] = close[t]! > Math.max(...before) ? 1 : close[t]! < Math.min(...before) ? -1 : side[t - 1]!;
    }
    expect(signalsOf({ family: "breakouts", bars: window })(close)).toEqual(side);
  }
});

test("the short way to the final capital agrees with the engine", () => {
  const { close } = prices(3).search;
  const [signals, returns, rates] = [signalsOf(HONEST)(close), returnsOf(close), ratesOf(COSTS, close)];
  const { metrics } = measured(signals, returns, rates, 252);
  expect(finalCapital(signals, returns, rates, 0) - 1).toBeCloseTo(metrics.totalReturn, 10);
});

test("the checksum is SHA-256", () => {
  for (const length of [0, 1, 55, 56, 63, 64, 1000]) {
    const bytes = Uint8Array.from({ length }, (_, i) => (i * 7) & 255);
    expect(sha256(bytes)).toBe(createHash("sha256").update(bytes).digest("hex"));
  }
});

test("rules have one name for each setting", () => {
  const rules: Rule[] = [HONEST, PEEK, ...MOMENTUM, { family: "breakouts", bars: 1 }, { family: "band-reversal", bars: 5, width: 1.5 }];
  expect(new Set(rules.map(ruleKey)).size).toBe(rules.length);
});

test("settings that give the same signals at every bar are one try", async () => {
  const { lab, study, market } = start();
  const tries = async (bars: number, width: number) => {
    await lab.run({ study, market: market.id, rules: [{ family: "band-reversal", bars, width }], costs: COSTS }, pulse);
    return lab.count(study, market.id).trials;
  };
  // The last of 5 closes is never more than 2 standard deviations from their mean, so neither ever trades.
  expect([await tries(20, 1), await tries(5, 2), await tries(5, 2.5), await tries(20, 1.5)]).toEqual([1, 2, 2, 3]);
});
