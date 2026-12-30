// @vitest-environment node
import { beforeAll, expect, test } from "vitest";
import type { Engine } from "../src/engine/api.ts";
import { Lab } from "../src/engine/lab.ts";
import { Pulse } from "../src/engine/pulse.ts";
import { compareParts } from "./parts.ts";
import { readGolden } from "./read.ts";
import { compareStudies } from "./studies.ts";

const golden = readGolden();
const NAMES = Object.keys(golden);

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
