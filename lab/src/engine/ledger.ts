/**
 * The list of everything that a study tried, a port of `fluke.honesty.ledger` that lives as long as
 * the page. A try is written down before its result is computed.
 */
import type { Costs, LedgerCount } from "./api.ts";
import { GROUPS, isFree } from "./engine.ts";

/** A final period is not new if more than this share of its bars was used before. */
const KNOWN_SHARE = 0.01;

export interface Opening {
  readonly number: number;
  /** Milliseconds since 1970. */
  readonly opened: number;
  /** How often this study had opened new data before. */
  readonly earlier: number;
  /** Share of the bars that the study had used before. */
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
  readonly seen: Set<string>;
  readonly entries: Entry[];
}

export const costsKey = ({ fee, spread, slippage }: Costs): string => [fee, spread, slippage].join(" ");

export class Ledger {
  readonly #markets = new Map<string, OfMarket>();
  readonly #marks: Set<string>[] = [];
  readonly #openings: Opening[] = [];
  readonly #outcomes: { market: string; trial: string; value: number }[] = [];

  /** Count tries. `marks` are those of the bars; they are kept once for each market. Returns which
   * of the tries were new. */
  record(market: string, trials: readonly string[], marks: () => Set<string>): boolean[] {
    let about = this.#markets.get(market);
    if (!about) {
      about = { seen: new Set(), entries: [] };
      this.#markets.set(market, about);
      this.#marks.push(marks());
    }
    const { seen } = about;
    return trials.map((trial) => {
      const isNew = !seen.has(trial);
      seen.add(trial);
      return isNew;
    });
  }

  /** Keep what tries reached that were counted before. */
  measure(market: string, costs: Costs, results: ReadonlyMap<string, Float64Array>): void {
    const about = this.#markets.get(market);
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
    const about = this.#markets.get(market);
    const name = costsKey(costs);
    const entries = about?.entries.filter((entry) => entry.costs === name) ?? [];
    return trials.every((trial) => entries.some((entry) => entry.rows.has(trial)));
  }

  /** The results of all tries by market, with these costs if there are any. Otherwise the last ones
   * with other costs, and those without costs only if nothing else is there. */
  measured(costs: Costs): Map<string, Kept> {
    const name = costsKey(costs);
    const result = new Map<string, Kept>();
    for (const [market, about] of this.#markets) {
      const kept = new Map<string, { rank: number; row: Float32Array }>();
      for (const entry of about.entries) {
        const rank = entry.costs === name ? 2 : Number(entry.paid);
        for (const [trial, row] of entry.rows)
          if ((kept.get(trial)?.rank ?? 0) <= rank) kept.set(trial, { rank, row });
      }
      result.set(market, {
        keys: [...kept.keys()],
        rows: Array.from(kept.values(), ({ row }) => row),
        missing: about.seen.size - kept.size,
      });
    }
    return result;
  }

  /** Note that new data are looked at now. This is no new try. */
  openFinal(marks: Set<string>): Opening {
    let known = 0;
    for (const kept of this.#marks) {
      let shared = 0;
      for (const mark of marks) if (kept.has(mark)) shared++;
      if (marks.size) known = Math.max(known, shared / marks.size);
    }
    this.#marks.push(marks);
    const number = this.#openings.length;
    const opening = { number, opened: Date.now(), earlier: number, known, isNew: known <= KNOWN_SHARE };
    this.#openings.push(opening);
    return opening;
  }

  /** Note what a try reached in new data, so that it cannot be forgotten. */
  closeFinal(opening: Opening, market: string, trial: string, value: number): void {
    if (!opening.isNew || !this.holds(opening))
      throw new Error("What was reached in bars that were known before says nothing");
    this.#outcomes.push({ market, trial, value });
  }

  holds(opening: Opening): boolean {
    return this.#openings[opening.number] === opening;
  }

  get openings(): readonly Opening[] {
    return this.#openings;
  }

  /** The worst that a try reached in data that were new, or 1 without any. */
  worst(market: string, trial: string): number {
    const values = this.#outcomes.filter((o) => o.market === market && o.trial === trial);
    return values.length ? Math.max(...values.map(({ value }) => value)) : 1;
  }

  count(market: string): LedgerCount {
    let trials = 0;
    for (const { seen } of this.#markets.values()) trials += seen.size;
    return {
      trials,
      inMarket: this.#markets.get(market)?.seen.size ?? 0,
      finalOpenings: this.#openings.length,
    };
  }
}
