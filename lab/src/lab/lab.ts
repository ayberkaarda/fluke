import type {
  Costs,
  Engine,
  MarketInfo,
  Options,
  Progress,
  Rule,
  RunOfRule,
  StudyId,
  World,
} from "../engine/api.ts";
import { nameOf } from "./rules.ts";

/** 0.1 % of the traded amount for each change of position. */
export const COSTS: Costs = { fee: 0.001, spread: 0, slippage: 0 };

/** How long the worker may be silent. Any message of progress starts the time anew. */
export const PATIENCE = 10_000;

export type Trouble = "worker-timeout" | "worker-failed" | "worker-missing";

/** Everything that can go wrong with a calculation, as the page shows it. */
export class LabError extends Error {
  readonly trouble: Trouble;

  constructor(trouble: Trouble, options?: ErrorOptions) {
    super(trouble, options);
    this.name = "LabError";
    this.trouble = trouble;
  }
}

/** Where the prices of a study come from. */
export type Place =
  | { readonly kind: "made"; readonly world: World }
  /** `id` tells two files with the same name apart. */
  | { readonly kind: "own"; readonly id: number; readonly file: Blob; readonly name: string };

/** One question to a study: a market and what has been tried in it. */
export interface Desk {
  /** The name of the study. Everything about the same question has the same one. */
  readonly study: string;
  readonly place: Place;
}

interface Book {
  readonly study: StudyId;
  readonly results: Map<string, RunOfRule>;
}

export type Connect = () => Engine | Promise<Engine>;

/**
 * Asks the engine and keeps the answers, so that a place that was seen before opens at once.
 * If the worker stops answering, `restart` starts another one; the tries are then counted again
 * from the list that the page keeps.
 */
export class Lab {
  readonly #connect: Connect;
  #engine: Promise<Engine> | null = null;
  #kept = new Map<string, Promise<unknown>>();
  #books = new Map<string, Promise<Book>>();

  constructor(connect: Connect) {
    this.#connect = connect;
  }

  engine(): Promise<Engine> {
    this.#engine ??= Promise.resolve()
      .then(() => this.#connect())
      .catch((cause: unknown) => {
        throw new LabError("worker-missing", { cause });
      });
    return this.#engine;
  }

  restart(): void {
    const old = this.#engine;
    this.#engine = null;
    this.#kept = new Map();
    this.#books = new Map();
    old?.then(
      (engine) => {
        engine.close();
      },
      () => {
        // It never started, so there is nothing to stop.
      },
    );
  }

  /** The answer to a question that always has the same one. A failure is not kept. */
  keep<T>(name: string, ask: (engine: Engine) => Promise<T>): Promise<T> {
    const known = this.#kept.get(name);
    if (known !== undefined) return known as Promise<T>;
    const answer = this.engine().then(ask);
    this.#kept.set(name, answer);
    answer.catch(() => {
      if (this.#kept.get(name) === answer) this.#kept.delete(name);
    });
    return answer;
  }

  /** Remember a market that was just read, so that its file is not read twice. */
  adopt(place: Place, market: MarketInfo): void {
    this.#kept.set(marketName(place), Promise.resolve(market));
  }

  market(place: Place, options?: Options): Promise<MarketInfo> {
    return this.keep(marketName(place), async (engine) => {
      if (place.kind === "made") return engine.makeMarket(place.world, options);
      const read = await engine.readCsv(place.file, place.name, options);
      if (read.kind === "refused") throw new LabError("worker-failed");
      return read.market;
    });
  }

  study(name: string): Promise<StudyId> {
    return this.#book(name).then((book) => book.study);
  }

  /** The results of these rules. Rules that the study does not know yet are counted first. */
  async results(desk: Desk, rules: readonly Rule[], options?: Options): Promise<readonly RunOfRule[]> {
    const [engine, market, book] = await Promise.all([
      this.engine(),
      this.market(desk.place, options),
      this.#book(desk.study),
    ]);
    const missing = rules.filter((rule) => !book.results.has(nameOf(rule)));
    if (missing.length > 0) {
      const answer = await engine.run(
        { study: book.study, market: market.id, rules: missing, costs: COSTS },
        options,
      );
      for (const run of answer.rules) book.results.set(nameOf(run.rule), run);
    }
    return rules.map((rule) => {
      const run = book.results.get(nameOf(rule));
      if (run === undefined) throw new LabError("worker-failed");
      return run;
    });
  }

  #book(name: string): Promise<Book> {
    const known = this.#books.get(name);
    if (known !== undefined) return known;
    const book = this.engine().then(async (engine) => ({
      study: await engine.openStudy(),
      results: new Map<string, RunOfRule>(),
    }));
    this.#books.set(name, book);
    book.catch(() => this.#books.delete(name));
    return book;
  }
}

const marketName = (place: Place) =>
  place.kind === "made" ? `market ${JSON.stringify(place.world)}` : `file ${String(place.id)}`;

/** Run a question, and give up if the worker is silent for too long. */
export function watched<T>(
  ask: (options: Options) => Promise<T>,
  outer: AbortSignal,
  onProgress?: (progress: Progress) => void,
  patience: number = PATIENCE,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const inner = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const wait = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        reject(new LabError("worker-timeout"));
        inner.abort();
      }, patience);
    };
    const stop = () => {
      clearTimeout(timer);
      inner.abort();
    };
    outer.addEventListener("abort", stop, { once: true });
    wait();
    ask({
      signal: inner.signal,
      onProgress: (progress) => {
        if (inner.signal.aborted) return;
        wait();
        onProgress?.(progress);
      },
    })
      .then(resolve, (cause: unknown) => {
        reject(cause instanceof LabError ? cause : new LabError("worker-failed", { cause }));
      })
      .finally(() => {
        clearTimeout(timer);
        outer.removeEventListener("abort", stop);
      });
  });
}
