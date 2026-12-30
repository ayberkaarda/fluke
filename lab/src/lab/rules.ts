import type { HonestRule, Rule } from "../engine/api.ts";

/** The settings of the builder: the families of `fluke.strategies` with 224 settings in all. */
export type BuiltFamily = "crossings" | "momentum" | "breakouts" | "band-reversal";
export type BuiltRule = Extract<Rule, { family: BuiltFamily }>;

const SHORT = [3, 5, 8, 10, 15, 20, 25, 30] as const;
const LONG = [40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 180, 200] as const;
const BACK = [5, 10, 15, 20, 30, 40, 50, 60, 70, 80, 100, 120, 140, 160, 180, 200] as const;
const WIDTH = [1, 1.5, 2, 2.5] as const;

export const FAMILIES: readonly BuiltFamily[] = ["crossings", "momentum", "breakouts", "band-reversal"];

/** The values that the one or two sliders of a family go through. */
export function scales(family: BuiltFamily): readonly [readonly number[], readonly number[] | null] {
  if (family === "crossings") return [SHORT, LONG];
  if (family === "band-reversal") return [BACK, WIDTH];
  return [BACK, null];
}

export function build(family: BuiltFamily, first: number, second: number, peek: boolean): BuiltRule {
  const eye = peek ? { peek: true as const } : {};
  if (family === "crossings") return { family, short: first, long: second, ...eye };
  if (family === "band-reversal") return { family, bars: first, width: second, ...eye };
  return { family, bars: first, ...eye };
}

export function settings(rule: BuiltRule): readonly [number, number] {
  if (rule.family === "crossings") return [rule.short, rule.long];
  if (rule.family === "band-reversal") return [rule.bars, rule.width];
  return [rule.bars, 0];
}

/** The setting a family starts with. */
export function start(family: BuiltFamily, peek: boolean): BuiltRule {
  const [first, second] = scales(family);
  const at = family === "crossings" ? 3 : 2;
  return build(family, first[at] ?? 0, second?.[1] ?? 0, peek);
}

export const ALL: readonly BuiltRule[] = FAMILIES.flatMap((family) => {
  const [first, second] = scales(family);
  return first.flatMap((a) =>
    second === null ? [build(family, a, 0, false)] : second.map((b) => build(family, a, b, false)),
  );
});

/** All pairs of averages in a fixed mixed order, so that the first ones are not all alike. */
export function crossings(count: number): readonly BuiltRule[] {
  const pairs = ALL.filter((rule) => rule.family === "crossings");
  return pairs.map((_, i) => pairs[(i * 37 + 11) % pairs.length] as BuiltRule).slice(0, count);
}

export function nameOf(rule: Rule): string {
  const eye = rule.peek === true ? "!" : "";
  switch (rule.family) {
    case "crossings":
      return `c${String(rule.short)}/${String(rule.long)}${eye}`;
    case "momentum":
      return `m${String(rule.bars)}${eye}`;
    case "breakouts":
      return `b${String(rule.bars)}${eye}`;
    case "band-reversal":
      return `r${String(rule.bars)}/${String(rule.width)}${eye}`;
    case "coin-flips":
      return `f${String(rule.hold)}/${String(rule.seed)}/${String(rule.coin)}`;
  }
}

/** The same rule without the built-in mistake. */
export function honest(rule: Rule): HonestRule {
  switch (rule.family) {
    case "crossings":
      return { family: rule.family, short: rule.short, long: rule.long };
    case "momentum":
    case "breakouts":
      return { family: rule.family, bars: rule.bars };
    case "band-reversal":
      return { family: rule.family, bars: rule.bars, width: rule.width };
    case "coin-flips":
      return rule;
  }
}

export function distinct<R extends Rule>(rules: readonly R[]): readonly R[] {
  return [...new Map(rules.map((rule) => [nameOf(rule), rule])).values()];
}

export function peeking(rule: BuiltRule): BuiltRule {
  const [first, second] = settings(rule);
  return build(rule.family, first, second, true);
}
