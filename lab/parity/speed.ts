/** Measures how long the browser engine takes: pnpm --dir lab bench. Only on a quiet computer. */
import { chromium, firefox } from "@playwright/test";
import { preview } from "vite";
import type { Costs, HonestRule, World } from "../src/engine/api.ts";
import type { Tools } from "./main.ts";

const REPEATS = 5;
const WORLD: World = { weather: "clusters", seed: 1, searchReturns: 756, finalReturns: 504 };
const COSTS: Costs = { fee: 0.001, spread: 0.0004, slippage: 0.1 };
const coins: HonestRule[] = Array.from({ length: 1000 }, (_, coin) => ({ family: "coin-flips", hold: 21, seed: 1, coin }));
const backs = [5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 100, 120, 140, 160, 180, 200];
const longs = [40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 200];
/** The 224 settings of the builder. */
const grid: HonestRule[] = [
  ...[3, 5, 8, 10, 15, 20, 25, 30].flatMap((short) => longs.map((long) => ({ family: "crossings", short, long }) as const)),
  ...backs.map((bars) => ({ family: "momentum", bars }) as const),
  ...backs.map((bars) => ({ family: "breakouts", bars }) as const),
  ...backs.flatMap((bars) => [1, 1.5, 2, 2.5].map((width) => ({ family: "band-reversal", bars, width }) as const)),
];

const server = await preview({ configFile: `${import.meta.dirname}/vite.config.ts`, preview: { host: "127.0.0.1", port: 4390 } });
for (const kind of [chromium, firefox]) {
  const browser = await kind.launch({ headless: true });
  const page = await browser.newPage();
  await page.goto("http://127.0.0.1:4390/");
  await page.waitForFunction(() => "tools" in window);
  const seconds = await page.evaluate(async ([world, costs, race, builder, repeats]) => {
    const { connect } = (window as Window & { tools: Tools }).tools;
    const found: Record<string, number[]> = {};
    for (let round = 0; round < repeats; round++) {
      // A new worker each time, so nothing is remembered and nothing is compiled yet.
      const engine = connect();
      const time = async <T>(name: string, work: () => Promise<T>): Promise<T> => {
        const start = performance.now();
        const answer = await work();
        (found[name] ??= []).push((performance.now() - start) / 1000);
        return answer;
      };
      const { id: market } = await time("start and make a market", () => engine.makeMarket(world));
      const study = await engine.openStudy();
      await time("race of 1,000 rules over 1,260 returns", () => engine.race({ study, market, rules: race, costs, month: 21 }));
      // The race counts in its bars, so each verdict gets others.
      const another = async (seed: number) =>
        ({ study: await engine.openStudy(), market: (await engine.makeMarket({ ...world, seed })).id });
      const [first, second] = [await another(2), await another(3)];
      await time("verdict on 84 rules", () => engine.audit({ ...first, rules: builder.slice(0, 84), costs, openFinal: true }));
      await time("verdict on the best of 1,000 rules", () =>
        engine.audit({ ...second, rules: race, costs, openFinal: true }));
      await time("luck of 84 rules in 1,000 markets", () => engine.luck({ market, rules: builder.slice(0, 84), costs, worlds: 1000, period: "search" }));
      await time("one more rule", () => engine.luck({ market, rules: builder.slice(0, 85), costs, worlds: 1000, period: "search" }));
      await time("luck of all 224 settings", () => engine.luck({ market, rules: builder, costs, worlds: 1000, period: "search" }));
      engine.close();
    }
    return found;
  }, [WORLD, COSTS, coins, grid, REPEATS] as const);
  console.log(`${kind.name()} ${browser.version()}, median of ${String(REPEATS)} runs, fastest and slowest, in seconds`);
  for (const [name, times] of Object.entries(seconds)) {
    const sorted = times.toSorted((a, b) => a - b);
    const [least, middle, most] = [sorted[0]!, sorted[Math.floor(REPEATS / 2)]!, sorted.at(-1)!].map((x) => x.toFixed(2));
    console.log(`  ${name}: ${String(middle)} (${String(least)} to ${String(most)})`);
  }
  await browser.close();
}
await server.close();
