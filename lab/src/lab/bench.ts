import type { Place } from "./lab.ts";
import { ALL, type BuiltFamily, build, type BuiltRule, honest, nameOf, scales, settings, start } from "./rules.ts";

/**
 * What the visitor has tried in one market. A setting is put on the list before its result is
 * asked for, and it stays there until the page is closed. Seeing it again is no new try.
 */
export interface Bench {
  /** Names the study in the engine. */
  readonly study: string;
  readonly place: Place;
  readonly tried: readonly BuiltRule[];
  readonly rule: BuiltRule | null;
  readonly step: number;
  /** Rules that were checked for look-ahead. */
  readonly checked: readonly string[];
}

export function openBench(study: string, place: Place, rule: BuiltRule | null): Bench {
  return { study, place, tried: rule === null ? [] : [rule], rule, step: 0, checked: [] };
}

function count(tried: readonly BuiltRule[], rules: readonly BuiltRule[]): readonly BuiltRule[] {
  const known = new Set(tried.map(nameOf));
  const list = [...tried];
  for (const rule of rules) {
    if (known.has(nameOf(rule))) continue;
    known.add(nameOf(rule));
    list.push(rule);
  }
  return list.length === tried.length ? tried : list;
}

/** Try a setting. The corrections start again, because they are about another rule now. */
export function pick(bench: Bench, rule: BuiltRule): Bench {
  return { ...bench, rule, tried: count(bench.tried, [rule]), step: 0 };
}

export function pickFamily(bench: Bench, family: BuiltFamily): Bench {
  return pick(bench, start(family, bench.rule?.peek === true));
}

/** A drag counts one try for each value it passes, because each of them was computed and seen. */
export function slide(bench: Bench, which: 0 | 1, index: number): Bench {
  if (bench.rule === null) return bench;
  const [first, second] = scales(bench.rule.family);
  const [a, b] = settings(bench.rule);
  const peek = bench.rule.peek === true;
  return pick(
    bench,
    which === 0
      ? build(bench.rule.family, first[index] ?? a, b, peek)
      : build(bench.rule.family, a, second?.[index] ?? b, peek),
  );
}

export function setPeek(bench: Bench, peek: boolean): Bench {
  if (bench.rule === null) return bench;
  const [a, b] = settings(bench.rule);
  return pick(bench, build(bench.rule.family, a, b, peek));
}

/** Settings that were not tried yet, in a random order. */
export function untried(bench: Bench, most: number, random: () => number = Math.random): readonly BuiltRule[] {
  const peek = bench.rule?.peek === true;
  const known = new Set(bench.tried.map(nameOf));
  const left = ALL.map((rule) => {
    const [a, b] = settings(rule);
    return build(rule.family, a, b, peek);
  }).filter((rule) => !known.has(nameOf(rule)));
  for (let i = left.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    const one = left[i] as BuiltRule;
    left[i] = left[j] as BuiltRule;
    left[j] = one;
  }
  return left.slice(0, most);
}

export function addMany(bench: Bench, rules: readonly BuiltRule[]): Bench {
  return { ...bench, tried: count(bench.tried, rules), step: 0 };
}

/**
 * Look for look-ahead. A rule that peeks is then also run without the future. That result is seen
 * as well, so it goes on the list like any other try.
 */
export function checkNow(bench: Bench, step: number): Bench {
  if (bench.rule === null) return bench;
  const name = nameOf(bench.rule);
  const extra = bench.rule.peek === true ? [honest(bench.rule) as BuiltRule] : [];
  return {
    ...bench,
    step,
    tried: count(bench.tried, extra),
    checked: bench.checked.includes(name) ? bench.checked : [...bench.checked, name],
  };
}

export function isChecked(bench: Bench): boolean {
  return bench.rule !== null && bench.checked.includes(nameOf(bench.rule));
}
