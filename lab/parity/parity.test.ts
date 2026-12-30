// @vitest-environment node
import { beforeAll, expect, test } from "vitest";
import { Lab } from "../src/engine/lab.ts";
import { Pulse } from "../src/engine/pulse.ts";
import { compareParts } from "./parts.ts";
import { readGolden } from "./read.ts";
import { type Asked, compareRandomStudies, compareStudies } from "./studies.ts";

const golden = readGolden();
const NAMES = Object.keys(golden);

let parts: Awaited<ReturnType<typeof compareParts>>;
beforeAll(async () => {
  parts = await compareParts(golden);
});

test.each(NAMES.filter((name) => !name.endsWith("studies")))("%s agree with Python", (name) => {
  const { wrong, exact, near } = parts[name]!;
  expect(wrong).toEqual([]);
  expect(exact + near).toBeGreaterThan(10);
});

/** The engine without a worker. */
function connect(): Asked {
  const lab = new Lab();
  const pulse = new Pulse();
  return {
    openStudy: () => Promise.resolve(lab.openStudy()),
    makeMarket: (world) => Promise.resolve(lab.makeMarket(world)),
    readCsv: async (file, name) => lab.readCsv(new Uint8Array(await file.arrayBuffer()), name, pulse),
    audit: (request) => lab.audit(request, pulse),
    close: () => undefined,
  };
}

test("whole studies agree with Python", async () => {
  const { wrong, exact } = await compareStudies(golden, connect);
  expect(wrong).toEqual([]);
  expect(exact).toBeGreaterThan(200);
});

test("studies that nobody has chosen agree with Python", async () => {
  const { wrong, exact, near } = await compareRandomStudies(golden, connect);
  expect(wrong).toEqual([]);
  expect(exact + near).toBeGreaterThan(3000);
});
