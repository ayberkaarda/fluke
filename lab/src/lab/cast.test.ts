import { expect, test } from "vitest";
import { beatsCoin, howFar, keptOf, silenceOf, wayOf } from "./cast.ts";

const kept = (count: number) => keptOf({ regime: "all", promised: 0.9, kept: count, periods: 1000 });
const answers = (right: number, answered: number) => ({ answered, right });

test("the promise is kept from 88 to 92 in 100 and not beyond", () => {
  expect([879, 880, 900, 920, 921].map(kept)).toEqual(["under", "in", "in", "in", "over"]);
  expect(keptOf({ regime: "calm", promised: 0.9, kept: 0, periods: 0 })).toBeNull();
});

const cover = (kept: number, promised: number, regime: "all" | "calm" | "stormy" = "all", periods = 1000) => ({
  regime,
  promised,
  kept,
  periods,
});
const good = [cover(500, 0.5), cover(800, 0.8), cover(900, 0.9), cover(950, 0.95), cover(900, 0.9, "calm")];
const but = (...others: ReturnType<typeof cover>[]) => [
  ...good.filter((one) => !others.some((other) => other.regime === one.regime && other.promised === one.promised)),
  ...others,
];

test("a plain yes needs every promise and every kind of week", () => {
  expect(howFar(good)).toEqual({ answer: "in", missed: null, apart: [] });
  // The standard error of 950 in 1,000 is 6.9 weeks, so 13 of them can be luck and 14 are too many.
  expect([936, 937, 963, 964].map((kept) => howFar(but(cover(kept, 0.95))).answer)).toEqual(["almost", "in", "in", "almost"]);
  expect([879, 880, 920, 921].map((kept) => howFar(but(cover(kept, 0.9, "calm"))).answer)).toEqual([
    "almost",
    "in",
    "in",
    "almost",
  ]);
  // Kinds of weeks that did not occur say nothing, and other promises of a kind are too rough.
  expect(howFar(but(cover(0, 0.9, "stormy", 0), cover(700, 0.8, "calm"))).answer).toBe("in");
});

test("outside of the goal nothing is almost", () => {
  expect([879, 880, 920, 921].map((kept) => howFar(but(cover(kept, 0.9))).answer)).toEqual(["under", "almost", "almost", "over"]);
  expect(howFar(but(cover(879, 0.9), cover(927, 0.95))).answer).toBe("under");
  expect(howFar([cover(900, 0.9, "calm")]).answer).toBe("unknown");
  expect(howFar([cover(0, 0.9, "all", 0)]).answer).toBe("unknown");
});

test("the direction and the clearest miss are named", () => {
  const missed = (...others: ReturnType<typeof cover>[]) => {
    const found = howFar(but(...others)).missed;
    return found === null ? null : [found.direction, found.worst.kept];
  };
  // The published forecast: 882 is 1.9 standard errors too few, and 927 is 3.3.
  expect(missed(cover(488, 0.5), cover(783, 0.8), cover(882, 0.9), cover(927, 0.95))).toEqual(["under", 927]);
  expect(missed(cover(540, 0.5))).toEqual(["over", 540]);
  expect(missed(cover(540, 0.5), cover(927, 0.95))).toEqual(["both", 927]);
  expect(missed(cover(700, 0.9, "calm"))).toBeNull();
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
