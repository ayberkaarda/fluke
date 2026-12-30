/**
 * The list of everything that was tried, a port of `fluke.honesty.ledger` that lives as long as the
 * page. A try is written down before its result is computed.
 *
 * In Python a ledger is a file, and a second file knows nothing of the first. Here all studies of a
 * page write into the same `Notes`. What one of them did to some bars counts for every other one that
 * looks at the same bars, under whatever name.
 */
import type { Costs, LedgerCount } from "./api.ts";
import type { Prices } from "./backtest.ts";
import { marksOf } from "./bars.ts";
import { GROUPS, isFree } from "./engine.ts";

/** Bars are not new if more than this share of them was used before, and two markets with a larger
 * share in common are the same data. */
const KNOWN_SHARE = 0.01;

export interface Opening {
  /** Milliseconds since 1970. */
  readonly opened: number;
  /** How often new data had been opened before, by this study or in the same data. */
  readonly earlier: number;
  /** Share of the bars that had been used before. */
  readonly known: number;
  readonly isNew: boolean;
}

/** The results in one market, one row of 64 sums and the deviation for each try. */
export interface Kept {
  readonly keys: readonly string[];
  readonly rows: readonly Float32Array[];
  /** Tries without a result. */
  readonly missing: number;
}

interface Entry {
  readonly costs: string;
  readonly paid: boolean;
  readonly rows: Map<string, Float32Array>;
}

interface OfMarket {
  /** The marks of all bars, the new ones included. */
  readonly marks: ReadonlySet<string>;
  readonly seen: Set<string>;
  readonly entries: Entry[];
}

export const costsKey = ({ fee, spread, slippage }: Costs): string => [fee, spread, slippage].join(" ");

/** How much of the first is in the second. */
function share(marks: ReadonlySet<string>, others: ReadonlySet<string>): number {
  let shared = 0;
  for (const mark of marks) if (others.has(mark)) shared++;
  return marks.size ? shared / marks.size : 0;
}

/** What all studies of a page did. */
export class Notes {
  readonly markets = new Map<string, OfMarket>();
  /** The marks of the bars that were searched or opened. */
  readonly used: ReadonlySet<string>[] = [];
  readonly openings: { readonly opening: Opening; readonly market: string; readonly by: Ledger }[] = [];
  readonly outcomes: { readonly market: string; readonly trial: string; readonly value: number }[] = [];
  readonly #same = new Map<string, boolean>();

  about({ id, whole }: Prices): OfMarket {
    let about = this.markets.get(id);
    if (!about) {
      about = { marks: marksOf(whole), seen: new Set(), entries: [] };
      this.markets.set(id, about);
    }
    return about;
  }

  /** Whether two markets have bars in common. */
  same(one: string, other: string): boolean {
    if (one === other) return true;
    const pair = [one, other].sort().join(" ");
    let same = this.#same.get(pair);
    if (same === undefined) {
      const [a, b] = [this.markets.get(one)!.marks, this.markets.get(other)!.marks];
      same = (a.size < b.size ? share(a, b) : share(b, a)) > KNOWN_SHARE;
      this.#same.set(pair, same);
    }
    return same;
  }

  /** Whether somebody has looked at the new data of this market. */
  wasOpened(market: string): boolean {
    return this.openings.some((one) => one.market === market);
  }
}

/** One study, and what it has to know of the others. */
export class Ledger {
  readonly #notes: Notes;
  /** The tries of this study by market. */
  readonly #own = new Map<string, Set<string>>();

  constructor(notes = new Notes()) {
    this.#notes = notes;
  }

  /** Count tries. Returns which of them were new in this market. */
  record(prices: Prices, trials: readonly string[]): boolean[] {
    const { seen } = this.#notes.about(prices);
    if (!seen.size) this.#notes.used.push(marksOf(prices.search));
    const own = this.#own.get(prices.id) ?? new Set();
    this.#own.set(prices.id, own);
    return trials.map((trial) => {
      const isNew = !seen.has(trial);
      seen.add(trial);
      own.add(trial);
      return isNew;
    });
  }

  /** Keep what tries reached that were counted before. */
  measure(market: string, costs: Costs, results: ReadonlyMap<string, Float64Array>): void {
    const about = this.#notes.markets.get(market);
    if (!about || ![...results.keys()].every((trial) => about.seen.has(trial)))
      throw new Error("Only tries that were counted can have results");
    const name = costsKey(costs);
    const have = about.entries.filter((entry) => entry.costs === name);
    const rows = new Map<string, Float32Array>();
    for (const [trial, row] of results) {
      if (row.length !== GROUPS + 1) throw new Error("A result has 65 numbers");
      // Python keeps numbers of 32 bits, too.
      if (!have.some((entry) => entry.rows.has(trial))) rows.set(trial, Float32Array.from(row));
    }
    if (rows.size) about.entries.push({ costs: name, paid: !isFree(costs), rows });
  }

  knows(market: string, costs: Costs, trials: readonly string[]): boolean {
    const own = this.#own.get(market);
    const name = costsKey(costs);
    const entries = this.#notes.markets.get(market)?.entries.filter((entry) => entry.costs === name) ?? [];
    return trials.every((trial) => own?.has(trial) && entries.some((entry) => entry.rows.has(trial)));
  }

  /** The tries that count for a verdict in this market: all in the same data, and in other data
   * those of this study. */
  #counted(prices: Prices): Map<string, ReadonlySet<string>> {
    this.#notes.about(prices);
    const counted = new Map<string, ReadonlySet<string>>();
    for (const [market, { seen }] of this.#notes.markets) {
      const trials = this.#notes.same(prices.id, market) ? seen : this.#own.get(market);
      if (trials?.size) counted.set(market, trials);
    }
    return counted;
  }

  /** The results of all tries that count, by market, with these costs if there are any. Otherwise
   * the last ones with other costs, and those without costs only if nothing else is there. */
  measured(prices: Prices, costs: Costs): Map<string, Kept> {
    const name = costsKey(costs);
    const result = new Map<string, Kept>();
    for (const [market, trials] of this.#counted(prices)) {
      const kept = new Map<string, { rank: number; row: Float32Array }>();
      for (const entry of this.#notes.markets.get(market)!.entries) {
        const rank = entry.costs === name ? 2 : Number(entry.paid);
        for (const [trial, row] of entry.rows)
          if (trials.has(trial) && (kept.get(trial)?.rank ?? 0) <= rank) kept.set(trial, { rank, row });
      }
      result.set(market, {
        keys: [...kept.keys()],
        rows: Array.from(kept.values(), ({ row }) => row),
        missing: trials.size - kept.size,
      });
    }
    return result;
  }

  /** Note that new data are looked at now. This is no new try. */
  openFinal(prices: Prices): Opening {
    const marks = newMarks(prices);
    const known = Math.max(0, ...this.#notes.used.map((used) => share(marks, used)));
    const earlier = this.openings(prices).length;
    const opening = { opened: Date.now(), earlier, known, isNew: known <= KNOWN_SHARE };
    this.#notes.used.push(marks);
    this.#notes.openings.push({ opening, market: prices.id, by: this });
    return opening;
  }

  /** Note what a try reached in new data, so that it cannot be forgotten. */
  closeFinal(opening: Opening, market: string, trial: string, value: number): void {
    if (!opening.isNew || !this.holds(opening))
      throw new Error("What was reached in bars that were known before says nothing");
    this.#notes.outcomes.push({ market, trial, value });
  }

  /** Whether this study opened it. */
  holds(opening: Opening): boolean {
    return this.#notes.openings.some((one) => one.opening === opening && one.by === this);
  }

  /** The openings that count for this market: all in the same data, and in other data those of this
   * study. */
  openings(prices: Prices): Opening[] {
    this.#notes.about(prices);
    return this.#notes.openings
      .filter(({ market, by }) => by === this || this.#notes.same(prices.id, market))
      .map(({ opening }) => opening);
  }

  /** The worst that a try reached in data that were new, or 1 without any. */
  worst(market: string, trial: string): number {
    const values = this.#notes.outcomes.filter((o) => o.market === market && o.trial === trial);
    return values.length ? Math.max(...values.map(({ value }) => value)) : 1;
  }

  count(prices: Prices): LedgerCount {
    let trials = 0;
    let inMarket = 0;
    for (const [market, { size }] of this.#counted(prices)) {
      trials += size;
      if (this.#notes.same(prices.id, market)) inMarket += size;
    }
    return { trials, inMarket, finalOpenings: this.openings(prices).length };
  }
}

/** The marks of the new bars. */
function newMarks({ search, whole }: Prices): Set<string> {
  const from = search.close.length - 1;
  return marksOf({ time: whole.time.slice(from), close: whole.close.slice(from), volume: whole.volume });
}
