import { expect, test } from "vitest";
import { make, path } from "../../standin/engine.ts";
import type { RaceResult } from "../engine/api.ts";
import { BUILDER } from "../lab/scenes.ts";
import { isOutside, wasRight } from "./forecast.ts";
import { place, reach, scaleOf, ticks } from "./pile.ts";
import { goodMonths, layout, leaderAt, returnAt, ticksOf } from "./race.ts";

test("every market is one dot, also those beyond the end of the axis", () => {
  const values = Float64Array.from({ length: 1000 }, (_, i) => (i - 400) / 100);
  for (const width of [328, 400, 856, 1232]) {
    const scale = scaleOf(width, -0.8, 2);
    const dots = place(values, width, scale, 200);
    expect(dots.x).toHaveLength(1000);
    expect(new Set(dots.of).size).toBe(1000);
    expect(Math.min(...dots.x)).toBeGreaterThanOrEqual(0);
    expect(Math.max(...dots.x)).toBeLessThanOrEqual(width);
    expect(Math.max(...dots.y)).toBeLessThanOrEqual(200);
    expect(ticks(scale, width)).toContain(0);
  }
});

test("the axis reaches the rule and goes no further left than a loss of everything", () => {
  expect(reach([0, 0.1], 1.4)).toEqual([-0.8, 2]);
  expect(reach([0, 0.1], 2.5)[1]).toBe(3);
  expect(reach([0, 0.1], 5000)[1]).toBeGreaterThan(5000);
});

const race: RaceResult = {
  rules: 2,
  old: { returns: 2, capital: Float32Array.of(1, 1, 1.5, 0.5, 1.25, 2), ranking: Uint32Array.of(1, 0), months: 2, goodMonths: Uint16Array.of(1, 1) },
  fresh: { returns: 1, capital: Float32Array.of(1, 1, 1.5, 0.75), ranking: Uint32Array.of(0, 1), months: 1, goodMonths: Uint16Array.of(1, 0) },
  winner: 1,
  count: { trials: 2, inMarket: 2, finalOpenings: 1 },
};

test("the race follows the leader through the old data and the winner through the new", () => {
  expect([0, 1, 2].map((time) => returnAt(race, 1, time))).toEqual([0, -0.5, 1]);
  expect(leaderAt(race, 1)).toBe(0);
  expect(leaderAt(race, 2)).toBe(1);
  expect(goodMonths(race, 1, 2, 1)).toEqual([1, 2]);
});

test("no tick of the race stands left of a loss of everything", () => {
  for (const width of [360, 1440])
    for (const look of ["crowd", "paths"] as const)
      expect(Math.min(...ticksOf(layout(width, 770, look, 1.5)))).toBeGreaterThanOrEqual(-1);
});

test("a week outside its range and a wrong opinion are recognised", () => {
  const week = {
    result: -0.03,
    ranges: [{ promised: 0.9, low: -0.02, high: 0.02 }],
    rise: { low: 0.52, high: 0.6 },
    opinion: "up",
  } as const;
  expect(isOutside(week)).toBe(true);
  expect(wasRight(week)).toBe(false);
  expect(wasRight({ ...week, opinion: "none" })).toBeNull();
});

test("a rule of the stand-in that peeks sees the next close", () => {
  const { closes } = make(BUILDER);
  const rule = { family: "momentum", bars: 5 } as const;
  const total = (peek: boolean) => path(peek ? { ...rule, peek: true } : rule, closes, 0, 756, 0).metrics.totalReturn;
  expect(total(true)).toBeGreaterThan(total(false));
});
