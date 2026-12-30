import { type Page, expect, test } from "@playwright/test";
import type { HonestRule, World } from "../src/engine/api.ts";
import type { Tools } from "../parity/main.ts";
import type { Golden } from "../parity/golden.ts";
import { readGolden } from "../parity/read.ts";

type Open<T> = { -readonly [K in keyof T]: Open<T[K]> };
type InPage = Window & { tools: Tools };

const golden = readGolden();
let page: Page;
const trouble: string[] = [];

// The comparisons take seconds, and many times that on a busy computer.
test.describe.configure({ mode: "serial", timeout: 900_000 });
test.beforeAll(async ({ browser }, info) => {
  const address = String(info.config.metadata["parity"]);
  page = await browser.newPage();
  page.on("request", (request) => {
    if (!request.url().startsWith(address)) trouble.push(request.url());
  });
  page.on("console", (message) => {
    if (message.type() === "error") trouble.push(message.text());
  });
  page.on("pageerror", (error) => trouble.push(error.message));
  await page.goto(address);
  await page.waitForFunction(() => "tools" in window);
});
test.afterAll(async () => {
  await page.close();
});

const parts = (files: Golden, shifted = false) =>
  page.evaluate(([given, late]) => (window as InPage).tools.parts(given, late), [files, shifted] as const);
const studies = (files: Golden) => page.evaluate((given) => (window as InPage).tools.studies(given), files);
const randomStudies = (files: Golden) =>
  page.evaluate((given) => (window as InPage).tools.randomStudies(given), files);

test("the engine gives the answers of Python", async ({ browserName }) => {
  const outcomes = { ...(await parts(golden)), studies: await studies(golden), randomStudies: await randomStudies(golden) };
  const rows = Object.entries(outcomes);
  expect(rows).toHaveLength(11);
  for (const [name, { wrong, exact, near }] of rows) {
    expect(wrong, name).toEqual([]);
    expect(exact + near, name).toBeGreaterThan(10);
  }
  const total = (key: "exact" | "near" | "nearButSame"): string =>
    String(rows.reduce((sum, [, one]) => sum + one[key], 0));
  const farthest = Math.max(...rows.map(([, one]) => one.farthest)).toExponential(1);
  console.log(
    `${browserName}: ${total("exact")} values the same to the last bit; ${total("near")} within the tolerance, ` +
      `${total("nearButSame")} of them the same, the others at most ${farthest} apart`,
  );
});

test("one changed golden value is noticed, wherever it is", async () => {
  const changes: [string, (files: Open<Golden>) => void][] = [
    ["random", (files) => { files.random[0]!.normal[7]! *= 1 + 1e-8; }],
    ["markets", (files) => { files.markets[2]!.close[700]! *= 1 + 1e-8; }],
    ["runs", (files) => { files.runs[1]!.metrics[4]!.costs *= 1 + 2 ** -52; }],
    ["runs", (files) => { files.runs[0]!.trials[0] = files.runs[0]!.trials[1]!; }],
    ["statistics", (files) => { files.statistics[0]!.reality += 1 / 2001; }],
    ["leaks", (files) => { files.leaks[1]!.market = 3; }],
    ["finals", (files) => { files.finals[0]!.value *= 1 + 1e-8; }],
  ];
  for (const [name, change] of changes) {
    const files = structuredClone(golden) as Open<Golden>;
    change(files);
    const outcomes = await parts(files);
    expect(outcomes[name]!.wrongs, name).toBeGreaterThan(0);
  }
  const files = structuredClone(golden) as Open<Golden>;
  files.studies[2]!.audits[5]!.answer.trials++;
  expect((await studies(files)).wrongs).toBe(1);
  files["random-studies"] = files["random-studies"].slice(0, 5); // All of them were compared above.
  files["random-studies"][0]!.audits[0]!.answer.trials++;
  expect((await randomStudies(files)).wrongs).toBe(1);
});

test("a shift of all bars by one is noticed", async () => {
  const outcomes = await parts(golden, true);
  for (const name of ["runs", "positions", "statistics", "leaks", "finals"])
    expect(outcomes[name]!.wrongs, name).toBeGreaterThan(0);
});

const WORLD: World = { weather: "random-walk", seed: 1, searchReturns: 756, finalReturns: 504 };
const COSTS = { fee: 0.001, spread: 0, slippage: 0 };

test("long work tells how far it is and stops when it is cancelled", async () => {
  const rules: HonestRule[] = Array.from({ length: 300 }, (_, i) => ({ family: "band-reversal", bars: 100 + i, width: 1 }));
  const found = await page.evaluate(async ([world, costs, all]) => {
    const { connect, isEngineError } = (window as InPage).tools;
    const engine = connect();
    const { id: market } = await engine.makeMarket(world);
    const stop = new AbortController();
    const stages = new Set<string>();
    let values = 0;
    const began = performance.now();
    const code = await engine
      .luck({ market, rules: all, costs, worlds: 1000, period: "search" }, {
        signal: stop.signal,
        onProgress: ({ stage, values: some }) => {
          stages.add(stage);
          values += some?.length ?? 0;
          if (values > 3) stop.abort();
        },
      })
      .then(() => "finished", (error: unknown) => (isEngineError(error) ? error.code : "other"));
    // The worker is free again soon.
    const study = await engine.openStudy();
    const { count } = await engine.run({ study, market, rules: all.slice(0, 1), costs });
    const seconds = (performance.now() - began) / 1000;
    engine.close();
    const late = await engine.openStudy().catch((error: unknown) => (isEngineError(error) ? error.code : "other"));
    return { code, stages: [...stages], values, trials: count.trials, seconds, late };
  }, [WORLD, COSTS, rules] as const);
  expect(found).toMatchObject({ code: "cancelled", stages: ["luck"], trials: 1, late: "closed" });
  expect(found.values).toBeGreaterThan(3);
});

test("a file of the user is read in the worker", async () => {
  const found = await page.evaluate(async () => {
    const engine = (window as InPage).tools.connect();
    const good = await engine.readCsv(new Blob(["date,close\n2024-01-01,1\n2024-01-02,2\n"]), "a.csv");
    const bad = await engine.readCsv(new Blob(["date,close\n2024-01-01,x\n2024-01-02,2\n"]), "b.csv");
    engine.close();
    return { closes: good.kind === "market" && Array.from(good.market.searchCloses), bad };
  });
  expect(found.closes).toEqual([1, 2]);
  expect(found.bad).toMatchObject({ kind: "refused", problems: [{ line: 2, code: "not-a-number", text: "x" }] });
});

test("a file that is gone gives an error of the engine", async () => {
  const code = await page.evaluate(async () => {
    const { connect, isEngineError } = (window as InPage).tools;
    const engine = connect();
    const gone = new Blob(["x"]);
    gone.arrayBuffer = () => Promise.reject(new DOMException("It was moved", "NotReadableError"));
    const found = await engine.readCsv(gone, "a.csv").catch((error: unknown) => (isEngineError(error) ? error.code : "other"));
    engine.close();
    return found;
  });
  expect(code).toBe("failed");
});

test("nothing was asked of another host, and no policy was broken", () => {
  expect(trouble).toEqual([]);
});
