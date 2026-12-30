import { expect, test } from "vitest";
import { beatsCoin, keptOf, silenceOf, wayOf } from "./cast.ts";

const kept = (count: number) => keptOf({ regime: "all", promised: 0.9, kept: count, periods: 1000 });
const answers = (right: number, answered: number) => ({ answered, right });

test("the promise is kept from 88 to 92 in 100 and not beyond", () => {
  expect([879, 880, 900, 920, 921].map(kept)).toEqual(["under", "in", "in", "in", "over"]);
  expect(keptOf({ regime: "calm", promised: 0.9, kept: 0, periods: 0 })).toBeNull();
});

test("a few lucky answers are no skill", () => {
  expect(beatsCoin(answers(6, 10))).toBe(false);
  expect(beatsCoin(answers(600, 1000))).toBe(true);
  expect(beatsCoin(answers(0, 0))).toBe(false);
});

test("the headline about the direction follows the opinions", () => {
  expect(wayOf(answers(0, 0), 1000)).toBe("none");
  expect(wayOf(answers(45, 90), 1000)).toBe("no");
  expect(wayOf(answers(130, 224), 1000)).toBe("rarely");
  expect(wayOf(answers(500, 800), 1000)).toBe("often");
});

test("a difference between the weeks with and without an opinion is only told if it is clear", () => {
  const forced = answers(517, 1000);
  expect(silenceOf(answers(140, 224), forced)).toBe("more");
  expect(silenceOf(answers(118, 224), forced)).toBe("unclear");
  expect(silenceOf(answers(90, 224), forced)).toBe("less");
  expect(silenceOf(answers(0, 0), forced)).toBe("always");
  expect(silenceOf(forced, forced)).toBe("never");
  // Numbers that cannot belong together lead to no claim.
  expect(silenceOf(answers(200, 224), answers(100, 1000))).toBe("unknown");
  expect(silenceOf(answers(140, 224), undefined)).toBe("unknown");
});
