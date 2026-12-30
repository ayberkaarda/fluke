// @vitest-environment node
import { readFileSync } from "node:fs";
import { beforeAll, expect, test } from "vitest";
import type { Engine } from "../src/engine/api.ts";
import { Lab } from "../src/engine/lab.ts";
import { Pulse } from "../src/engine/pulse.ts";
import type { Golden } from "./golden.ts";
import { compareParts } from "./parts.ts";
import { compareStudies } from "./studies.ts";

const NAMES = ["random", "distributions", "markets", "runs", "positions", "statistics", "leaks", "finals", "studies", "files"];
const golden = Object.fromEntries(
  NAMES.map((name) => [name, JSON.parse(readFileSync(`../golden/${name}.json`, "utf-8")) as unknown]),
) as unknown as Golden;

let parts: Awaited<ReturnType<typeof compareParts>>;
beforeAll(async () => {
  parts = await compareParts(golden);
});

test.each(NAMES.filter((name) => name !== "studies"))("%s agree with Python", (name) => {
  const { wrong, exact, near } = parts[name]!;
  expect(wrong).toEqual([]);
  expect(exact + near).toBeGreaterThan(10);
});

test("whole studies agree with Python", async () => {
  const lab = new Lab();
  const engine: Pick<Engine, "openStudy" | "makeMarket" | "audit"> = {
    openStudy: () => Promise.resolve(lab.openStudy()),
    makeMarket: (world) => Promise.resolve(lab.makeMarket(world)),
    audit: (request) => lab.audit(request, new Pulse()),
  };
  const outcome = await compareStudies(golden, engine);
  expect(outcome.wrong).toEqual([]);
  expect(outcome.exact).toBeGreaterThan(100);
});
