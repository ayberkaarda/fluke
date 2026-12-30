/** What the best of several rules reaches in markets without any signal. */
import { type Costs, type HonestRule, LIMITS, type LuckResult, type World } from "./api.ts";
import { type Prices, newReturns } from "./backtest.ts";
import { returnsOf } from "./bars.ts";
import { capitalOf, finalCapital, measured, ratesOf } from "./engine.ts";
import { costsKey } from "./ledger.ts";
import { closesOf, permuted } from "./market.ts";
import type { Pulse } from "./pulse.ts";
import { type Signals, ruleKey, signalsOf } from "./rules.ts";

/** Markets with signals of their own begin here, far from the seeds that somebody types in. */
const FIRST_SEED = 2 ** 40;
const KEPT_BYTES = 64_000_000;
const POINTS = 64;

/** The markets without a signal that belong to one market, and what rules reached in them. */
export class Luck {
  readonly #prices: Prices;
  readonly #world: World | null;
  readonly #closes: Float64Array[] = [];
  /** The final capital of each rule in each market. A builder asks again with one more rule. */
  readonly #reached = new Map<string, Float64Array>();

  constructor(prices: Prices, world: World | null) {
    this.#prices = prices;
    this.#world = world;
  }

  /** The closes of market number `w`, old and new data together. */
  close(w: number): Float64Array {
    const kept = this.#closes[w];
    if (kept) return kept;
    const made = this.#make(w);
    if ((w + 1) * made.byteLength <= KEPT_BYTES) this.#closes[w] = made;
    return made;
  }

  #make(w: number): Float64Array {
    if (this.#world) {
      const { weather, searchReturns, finalReturns, volatility = 0.01 } = this.#world;
      return closesOf({ weather, searchReturns, finalReturns, volatility, seed: FIRST_SEED + w }).close;
    }
    // The changes of the old and of the new data stay where they are, so the old part of these
    // markets says nothing about the new prices.
    const { search, whole } = this.#prices;
    const known = search.close.length;
    const old = permuted(search.close, w);
    if (newReturns(this.#prices) === 0) return old;
    const fresh = permuted(whole.close.slice(known - 1), FIRST_SEED + w);
    const close = new Float64Array(whole.close.length);
    close.set(old);
    for (let t = 1; t < fresh.length; t++) close[known - 1 + t] = (old[known - 1]! * fresh[t]!) / fresh[0]!;
    return close;
  }

  async of(
    rules: readonly HonestRule[], costs: Costs, worlds: number, period: "search" | "final", pulse: Pulse,
  ): Promise<LuckResult> {
    const known = this.#prices.search.close.length;
    const from = period === "search" ? 0 : known - 1;
    const to = period === "search" ? known - 1 : this.#prices.whole.close.length - 1;
    const name = `${period} ${costsKey(costs)} `;
    const signals = rules.map(signalsOf);
    const reached = rules.map((rule) => this.#reached.get(name + ruleKey(rule)) ?? new Float64Array(worlds).fill(NaN));
    const wide = reached.map((row) => {
      if (row.length >= worlds) return row;
      const longer = new Float64Array(worlds).fill(NaN);
      longer.set(row);
      return longer;
    });
    const at = gridOf(to - from);
    const best = new Float64Array(worlds);
    const paths = new Float64Array(worlds * at.length);
    let told = 0;
    for (let w = 0; w < worlds; w++) {
      const whole = this.close(w);
      // In the old data a rule sees the old data only.
      const close = period === "search" ? whole.subarray(0, known) : whole;
      const returns = returnsOf(close);
      const rates = ratesOf(costs, close);
      let top = 0;
      for (let r = 0; r < rules.length; r++) {
        const row = wide[r]!;
        if (Number.isNaN(row[w])) row[w] = finalCapital(signals[r]!(close), returns, rates, from, to);
        if (row[w]! > wide[top]![w]!) top = r;
      }
      best[w] = wide[top]![w]! - 1;
      const capital = pathOf(signals[top]!, close, returns, rates, from, to);
      at.forEach((t, i) => (paths[w * at.length + i] = capital[t]!));
      await pulse.beat("luck", w + 1, worlds, () => {
        const values = best.slice(told, w + 1);
        told = w + 1;
        return { values };
      });
    }
    rules.forEach((rule, r) => this.#reached.set(name + ruleKey(rule), wide[r]!));
    return {
      worlds,
      source: this.#world ? "other-markets" : "shuffled-changes",
      best,
      single: wide[0]!.slice(0, worlds).map((capital) => capital - 1),
      band: bandOf(paths, at, worlds),
      paths: Float32Array.from(paths.subarray(0, Math.min(worlds, LIMITS.luckPaths) * at.length)),
    };
  }
}

function pathOf(
  signals: Signals, close: Float64Array, returns: Float64Array, rates: Float64Array, from: number, to: number,
): Float64Array {
  const row = signals(close);
  const held = from > 0 ? row[from - 1]! : 0;
  return capitalOf(measured(row.slice(from), returns.slice(from, to), rates.slice(from), 1, held).net);
}

/** At most 65 places from 0 to the end, with equal steps but for the last one. */
function gridOf(end: number): Uint32Array {
  const step = Math.max(1, Math.ceil(end / POINTS));
  const at: number[] = [];
  for (let t = 0; t < end; t += step) at.push(t);
  return Uint32Array.from([...at, end]);
}

function bandOf(paths: Float64Array, at: Uint32Array, worlds: number): LuckResult["band"] {
  const low = new Float64Array(at.length);
  const high = new Float64Array(at.length);
  const cut = Math.floor(worlds * 0.05);
  for (let i = 0; i < at.length; i++) {
    const values = Float64Array.from({ length: worlds }, (_, w) => paths[w * at.length + i]!).sort();
    low[i] = values[cut]!;
    high[i] = values[worlds - 1 - cut]!;
  }
  return { at, low, high };
}
