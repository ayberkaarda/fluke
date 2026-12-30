/**
 * Finds rules that use bars which were not known yet, a port of `fluke.honesty.leakage`: the later
 * bars are taken away or replaced at many places, and no earlier signal may change.
 *
 * The rules of the lab are pure functions of the closes. So what Python does against rules that
 * throw dice, remember earlier calls or fail is not needed here.
 */
import type { Leak, LookAheadReport, Rule } from "./api.ts";
import { type Bars, returnsOf } from "./bars.ts";
import { STEADY } from "./engine.ts";
import { must } from "./errors.ts";
import type { Pulse } from "./pulse.ts";
import { Random } from "./random.ts";
import { type Signals, ruleKey, signalsOf } from "./rules.ts";

const CUTS = 100;
const TOLERANCE = 1e-9;
const BLOCK_BYTES = 64_000_000;
const JUMP = 7;
const JUMPS = 3;
const LIMIT = 1000 * (1 - 1e-9);
const FUTURES = ["rise", "fall", "noise"] as const;

/** What was found out about rules in one market. Only `of` can make one, so a verdict
 * can rely on it. */
export class LeakReport implements LookAheadReport {
  readonly #market: Bars;
  readonly #rules: ReadonlySet<string>;
  readonly outcome: "leak" | "nothing-found";
  readonly places: number;
  readonly first: Leak | null;
  readonly largest: Leak | null;
  readonly changes: number;
  readonly #own: undefined;

  private constructor(market: Bars, rules: readonly Rule[], places: number, leaks: readonly Leak[], changes: number) {
    this.#market = market;
    this.#rules = new Set(rules.map(ruleKey));
    this.places = places;
    this.outcome = leaks.length ? "leak" : "nothing-found";
    this.first = pick(leaks, (one, best) => one.bar < best.bar);
    this.largest = pick(leaks, (one, best) => one.size > best.size);
    this.changes = changes;
  }

  /** Whether the engine made this object, and not somebody who copied its shape. */
  static made(report: object): boolean {
    return #own in report;
  }

  /** Whether the report is about all of these rules in this very market. */
  covers(market: Bars, rules: readonly Rule[]): boolean {
    return market === this.#market && rules.every((rule) => this.#rules.has(ruleKey(rule)));
  }

  /** What can be sent to the page. */
  get plain(): LookAheadReport {
    const { outcome, places, first, largest, changes } = this;
    return { outcome, places, first, largest, changes };
  }

  /** `memory` keeps what is known about rules in this market, so that nothing is checked twice. */
  static async of(bars: Bars, rules: readonly Rule[], pulse: Pulse, memory: LeakMemory, seed = 0): Promise<LeakReport> {
    must(bars.close.length >= 3, "The look-ahead check needs at least 3 bars");
    const places = placesOf(bars, seed);
    const size = Math.max(1, Math.floor(BLOCK_BYTES / (8 * bars.close.length)));
    const unknown = [...new Map(rules.map((rule) => [ruleKey(rule), rule]))].filter(([key]) => !memory.has(key));
    for (let from = 0; from < unknown.length; from += size) {
      const batch = unknown.slice(from, from + size);
      const some = batch.map(([, rule]) => new Suspect(signalsOf(rule), bars));
      await look(some, bars, places, seed, pulse, from / unknown.length, batch.length / unknown.length);
      batch.forEach(([key], i) => memory.set(key, some[i]!.about));
    }
    const about = rules.map((rule) => memory.get(ruleKey(rule))!);
    const leaks = METHODS.flatMap((method) =>
      about.flatMap((one, rule) => one.leaks.filter((leak) => leak.method === method).map((leak) => ({ ...leak, rule }))),
    );
    return new LeakReport(bars, rules, places.length, leaks, about.reduce((total, { changes }) => total + changes, 0));
  }
}

const METHODS = ["future taken away", "future replaced"] as const;

type OwnLeak = Omit<Leak, "rule">;

/** By the key of the rule. For one market and one seed. */
export type LeakMemory = Map<string, { readonly leaks: readonly OwnLeak[]; readonly changes: number }>;

function pick(leaks: readonly Leak[], better: (one: Leak, best: Leak) => boolean): Leak | null {
  let best: Leak | null = null;
  for (const leak of leaks) if (!best || better(leak, best)) best = leak;
  return best;
}

type Method = Leak["method"];

/** One rule, its signals of the whole series, and what changed so far. */
class Suspect {
  readonly signals: Signals;
  readonly full: Float64Array;
  readonly #invisible: number;
  readonly #found = new Map<Method, { early: OwnLeak; large: OwnLeak }>();
  #shorter: { known: number; row: Float64Array } | null = null;

  constructor(signals: Signals, bars: Bars) {
    this.signals = signals;
    this.full = signals(bars.close);
    let largest = 0;
    for (const x of returnsOf(bars.close)) largest = Math.max(largest, Math.abs(x));
    this.#invisible = STEADY / (1 + largest);
  }

  /** The signals of a shorter series. Each length is compared with the next one. */
  shorten(known: number, row: Float64Array): void {
    if (this.#shorter) this.#compare("future taken away", this.#shorter.known, this.#shorter.row, row, row);
    this.#shorter = { known, row };
  }

  finish(): void {
    if (this.#shorter) this.#compare("future taken away", this.#shorter.known, this.#shorter.row, this.full, this.full);
    this.#shorter = null;
  }

  replace(known: number, row: Float64Array): void {
    this.#compare("future replaced", known, row, this.full, this.full);
  }

  #compare(method: Method, known: number, one: Float64Array, other: Float64Array, scale: Float64Array): void {
    let first = -1;
    let most = 0;
    let place = 0;
    for (let t = 0; t < known; t++) {
      const change = Math.abs(one[t]! - other[t]!);
      if (change === 0) continue;
      if (first < 0) first = t;
      if (change > most) {
        most = change;
        place = t;
      }
    }
    if (first < 0) return;
    // What counts as rounding depends on the size of the positions.
    let size = 0;
    for (let t = 0; t < scale.length - 1; t++) size = Math.max(size, Math.abs(scale[t]!));
    const tolerance = Math.max(TOLERANCE * size, this.#invisible);
    if (most <= tolerance) return;
    while (Math.abs(one[first]! - other[first]!) <= tolerance) first++;
    const leak = (bar: number): OwnLeak => ({
      method, bar, known, size: Math.abs(one[bar]! - other[bar]!),
    });
    const early = leak(first);
    const large = early.size === most ? early : leak(place);
    const before = this.#found.get(method);
    this.#found.set(method, {
      early: before && before.early.bar <= first ? before.early : early,
      large: before && before.large.size >= most ? before.large : large,
    });
  }

  get about(): { leaks: OwnLeak[]; changes: number } {
    let changes = 0;
    for (let t = 1; t < this.full.length; t++) if (this.full[t] !== this.full[t - 1]) changes++;
    return { leaks: [...this.#found.values()].flatMap(({ early, large }) => [early, large]), changes };
  }
}

async function look(
  some: readonly Suspect[], bars: Bars, places: readonly number[], seed: number, pulse: Pulse,
  before: number, share: number,
): Promise<void> {
  const steps = 4 * places.length;
  let step = 0;
  const beat = (): Promise<void> => pulse.beat("look-ahead", Math.round((before + (share * step) / steps) * 1000), 1000);
  for (const known of places) {
    step++;
    if (known < 2) continue;
    const close = bars.close.slice(0, known);
    for (const suspect of some) {
      suspect.shorten(known, suspect.signals(close));
      await beat();
    }
  }
  for (const suspect of some) suspect.finish();
  for (const known of places)
    for (const close of futures(bars.close, known, seed)) {
      step++;
      for (const suspect of some) {
        suspect.replace(known, suspect.signals(close));
        await beat();
      }
    }
}

/** Where to cut, as the number of bars that stay known, in rising order. */
export function placesOf(bars: Bars, seed: number): number[] {
  const n = bars.close.length;
  const sections = Math.max(1, CUTS - Math.floor(CUTS / 2));
  const width = (n - 1) / sections;
  const random = new Random([seed, n]);
  const places = new Set([1, 2]);
  for (let i = 0; i < sections; i++) {
    const from = i * width + 1;
    const to = i === sections - 1 ? n : (i + 1) * width + 1;
    places.add(Math.min(Math.floor(from + (to - from) * random.uniform()), n - 1));
  }
  // Then before and after the largest falls, rises and volumes in turn, until there are enough.
  const returns = returnsOf(bars.close);
  const volume = bars.volume.slice(1).map((v) => (Number.isNaN(v) ? -1 : v));
  const order = (value: (i: number) => number): Uint32Array =>
    Uint32Array.from(returns, (_, i) => i).sort((a, b) => value(a) - value(b) || a - b);
  const orders = [order((i) => returns[i]!), order((i) => -returns[i]!), order((i) => -volume[i]!)];
  const enough = Math.min(CUTS, n - 1);
  for (let i = 0; i < returns.length && places.size < enough; i++)
    for (const one of orders)
      for (const known of [one[i]! + 1, one[i]! + 2])
        if (places.size < enough && known < n) places.add(known);
  return [...places].sort((a, b) => a - b);
}

/** The same past with three other futures: a rise, a fall, and the usual moves in another order. */
export function* futures(close: Float64Array, known: number, seed: number): Generator<Float64Array> {
  const count = close.length - known;
  const returns = returnsOf(close);
  const random = new Random([seed, known]);
  const moves = Float64Array.from({ length: count }, () => {
    const move = 1 + returns[random.below(returns.length)]!;
    return Math.min(Math.max(move, 1 / LIMIT), LIMIT);
  });
  const before = close[known - 1]!;
  for (const future of FUTURES) {
    const other = close.slice();
    let growth = 1;
    for (let i = 0; i < count; i++) {
      const jump = future === "rise" ? JUMP : 1 / JUMP;
      growth *= future !== "noise" && i < JUMPS ? jump : moves[i]!;
      other[known + i] = Math.min(Math.max(before * growth, 2e-100), 5e99);
    }
    yield other;
  }
}
