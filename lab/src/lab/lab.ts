import type {
  AuditResult,
  Costs,
  Engine,
  HonestRule,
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
  /** `id` is that of the market, which follows from the prices. So the same prices are one place,
   * also from a file with another name. */
  | {
      readonly kind: "own";
      readonly id: string;
      readonly file: Blob;
      readonly name: string;
    };

/** One question to a study: a market and what has been tried in it. */
export interface Desk {
  /** The name of the study. Everything about the same question has the same one. */
  readonly study: string;
  readonly place: Place;
}

interface Book {
  readonly study: StudyId;
  /** Without the curves, which would fill the memory after many tries in a long file. */
  readonly results: Map<string, RunOfRule>;
  /** The last few with their curves. */
  readonly curves: Map<string, RunOfRule>;
}

/** What was done to the data. A new engine has to know it, or used data would look new. */
type Deed =
  | {
      readonly kind: "tried";
      readonly desk: Desk;
      readonly rules: readonly Rule[];
    }
  | {
      readonly kind: "opened";
      readonly desk: Desk;
      readonly rules: readonly HonestRule[];
      readonly name: string;
    };

interface Shared {
  readonly answer: Promise<unknown>;
  readonly control: AbortController;
  readonly tell: Set<NonNullable<Options["onProgress"]>>;
  /** How many still wait for the answer. */
  waiting: number;
  done: boolean;
}

export type Connect = () => Engine | Promise<Engine>;

/** How many answers of one kind are kept. A race takes 5 MB, a picture of luck 60 kB. */
const KEPT: Readonly<Record<string, number>> = { race: 2, luck: 40 };
const CURVES = 12;
const EMPTY = new Float64Array(0);

/**
 * Asks the engine and keeps the answers, so that a place that was seen before opens at once.
 * If the worker stops answering, `restart` starts another one. It is told first what the old one
 * had counted and opened.
 */
export class Lab {
  readonly #connect: Connect;
  #engine: Promise<Engine> | null = null;
  #told: Promise<void> | null = null;
  #kept = new Map<string, Shared>();
  #books = new Map<string, Promise<Book>>();
  #openings = new Map<string, Promise<AuditResult>>();
  readonly #deeds: Deed[] = [];
  readonly #listeners = new Set<() => void>();

  constructor(connect: Connect) {
    this.#connect = connect;
  }

  engine(): Promise<Engine> {
    this.#engine ??= Promise.resolve()
      .then(() => this.#connect())
      .then((engine) =>
        overheard(engine, () => {
          for (const listener of this.#listeners) listener();
        }),
      )
      .catch((cause: unknown) => {
        throw new LabError("worker-missing", { cause });
      });
    return this.#engine;
  }

  /** Hear of every sign of life of the worker, whoever asked for it. Returns how to stop that. */
  listen(listener: () => void): () => void {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  restart(): void {
    const old = this.#engine;
    this.#engine = null;
    this.#told = null;
    // The forecast is a file and not a calculation. Without a network it could not be read again.
    this.#kept = new Map([...this.#kept].filter(([name, { done }]) => done && name === "forecast"));
    this.#books = new Map();
    this.#openings = new Map();
    old?.then(
      (engine) => {
        engine.close();
      },
      () => {
        // It never started, so there is nothing to stop.
      },
    );
  }

  /**
   * The answer to a question that always has the same one. A failure is not kept. Several can wait
   * for one answer: the work is only cancelled when nobody waits any more.
   */
  keep<T>(
    name: string,
    ask: (engine: Engine, options: Options) => Promise<T>,
    options: Options = {},
  ): Promise<T> {
    const shared = this.#kept.get(name) ?? this.#share(name, ask);
    // The last one that was used is the last one to go.
    this.#kept.delete(name);
    this.#kept.set(name, shared);
    this.#thin(name);
    if (shared.done) return shared.answer as Promise<T>;
    const { signal, onProgress } = options;
    shared.waiting += 1;
    if (onProgress !== undefined) shared.tell.add(onProgress);
    return new Promise<T>((resolve, reject) => {
      const leave = () => {
        signal?.removeEventListener("abort", stop);
        shared.waiting -= 1;
        if (onProgress !== undefined) shared.tell.delete(onProgress);
      };
      const stop = () => {
        leave();
        if (shared.waiting === 0 && !shared.done) {
          // Whoever asks from now on gets a new answer, and not the one that is being cancelled.
          if (this.#kept.get(name) === shared) this.#kept.delete(name);
          shared.control.abort();
        }
        reject(new DOMException("Nobody waits for this any more", "AbortError"));
      };
      signal?.addEventListener("abort", stop);
      shared.answer.then(
        (value) => {
          if (signal?.aborted === true) return;
          leave();
          resolve(value as T);
        },
        (cause: unknown) => {
          if (signal?.aborted === true) return;
          leave();
          reject(cause instanceof Error ? cause : new Error(String(cause)));
        },
      );
      if (signal?.aborted === true) stop();
    });
  }

  #share<T>(name: string, ask: (engine: Engine, options: Options) => Promise<T>): Shared {
    const control = new AbortController();
    const tell: Shared["tell"] = new Set();
    const onProgress = (progress: Progress) => {
      for (const one of tell) one(progress);
    };
    const answer = this.engine().then((engine) => ask(engine, { signal: control.signal, onProgress }));
    const shared: Shared = { answer, control, tell, waiting: 0, done: false };
    this.#kept.set(name, shared);
    answer.then(
      () => {
        shared.done = true;
        this.#thin(name);
      },
      () => {
        if (this.#kept.get(name) === shared) this.#kept.delete(name);
      },
    );
    return shared;
  }

  #thin(name: string): void {
    const kind = name.split(" ", 1)[0] ?? "";
    const most = KEPT[kind];
    if (most === undefined) return;
    const same = [...this.#kept].filter(([one, { done }]) => done && one.startsWith(`${kind} `));
    for (const [one] of same.slice(0, Math.max(0, same.length - most))) this.#kept.delete(one);
  }

  /** Remember a market that was just read, so that its file is not read twice. */
  adopt(place: Place, market: MarketInfo): void {
    this.#kept.set(marketName(place), {
      answer: Promise.resolve(market),
      control: new AbortController(),
      tell: new Set(),
      waiting: 0,
      done: true,
    });
  }

  /** Free the memory of a market. What was tried and opened in it stays known. */
  async release(place: Place): Promise<void> {
    const kept = this.#kept.get(marketName(place));
    for (const name of [...this.#kept.keys()])
      if (name === marketName(place) || name.startsWith(`luck ${placeName(place)} `)) this.#kept.delete(name);
    for (const { desk } of this.#deeds) {
      if (placeName(desk.place) !== placeName(place)) continue;
      const book = await this.#books.get(desk.study);
      book?.results.clear();
      book?.curves.clear();
    }
    if (kept?.done === true) await (await this.engine()).forget(((await kept.answer) as MarketInfo).id);
  }

  /** How many answers are kept. For the tests. */
  get size(): number {
    return this.#kept.size;
  }

  market(place: Place, options?: Options): Promise<MarketInfo> {
    return this.keep(
      marketName(place),
      async (engine, own) => {
        if (place.kind === "made") return engine.makeMarket(place.world, own);
        const read = await engine.readCsv(place.file, place.name, own);
        if (read.kind === "refused") throw new LabError("worker-failed");
        return read.market;
      },
      options,
    );
  }

  study(name: string): Promise<StudyId> {
    return this.#book(name).then((book) => book.study);
  }

  /** The results of these rules without their curves. Rules that the study does not know yet are
   * counted first. */
  async results(desk: Desk, rules: readonly Rule[], options?: Options): Promise<readonly RunOfRule[]> {
    await this.#tell(options);
    const { results } = await this.#run(desk, rules, options);
    return rules.map((rule) => found(results, rule));
  }

  /** The same for one rule, with its curves. */
  async result(desk: Desk, rule: Rule, options?: Options): Promise<RunOfRule> {
    await this.#tell(options);
    const name = nameOf(rule);
    const book = await this.#run(desk, [rule], options);
    const known = book.curves.get(name);
    if (known !== undefined) return known;
    // The engine knows this try, so it is not counted again.
    book.results.delete(name);
    return found((await this.#run(desk, [rule], options)).curves, rule);
  }

  /** How many tries the engine counts for a verdict here. It can be more than this study has made. */
  async count(desk: Desk, options?: Options): Promise<number> {
    await this.#tell(options);
    const [engine, market, study] = await Promise.all([
      this.engine(),
      this.market(desk.place, options),
      this.study(desk.study),
    ]);
    return (await engine.count(study, market.id)).trials;
  }

  /**
   * The verdict about the best of these rules, with the new data. The same question opens them only
   * once; after another try it is another question. It is not cancelled, because nobody could say then whether they had been opened.
   */
  async open(desk: Desk, rules: readonly HonestRule[], options: Options = {}): Promise<AuditResult> {
    await this.#tell(options);
    await this.#run(desk, rules, options);
    const tried = this.#deeds.flatMap((deed) =>
      deed.kind === "tried" && deed.desk.study === desk.study ? deed.rules : [],
    );
    const name = `${placeName(desk.place)} ${desk.study} ${rules.map(nameOf).join()} of ${tried.map(nameOf).join()}`;
    if (!this.#deeds.some((deed) => deed.kind === "opened" && deed.name === name))
      this.#deeds.push({ kind: "opened", desk, rules, name });
    return this.#audit(name, desk, rules, options);
  }

  #audit(
    name: string,
    desk: Desk,
    rules: readonly HonestRule[],
    { onProgress }: Options,
  ): Promise<AuditResult> {
    const known = this.#openings.get(name);
    if (known !== undefined) return known;
    const answer = Promise.all([this.engine(), this.market(desk.place), this.study(desk.study)]).then(
      ([engine, market, study]) =>
        engine.audit(
          { study, market: market.id, rules, costs: COSTS, openFinal: true },
          onProgress === undefined ? {} : { onProgress },
        ),
    );
    this.#openings.set(name, answer);
    answer.catch(() => {
      if (this.#openings.get(name) === answer) this.#openings.delete(name);
    });
    return answer;
  }

  /** Tell a new engine what the old one knew, in the same order. */
  #tell(options: Options = {}): Promise<void> {
    this.#told ??= this.#replay(
      options.onProgress === undefined ? {} : { onProgress: options.onProgress },
    ).catch((cause: unknown) => {
      this.#told = null;
      throw cause;
    });
    return this.#told;
  }

  async #replay(options: Options): Promise<void> {
    for (const deed of [...this.#deeds]) {
      await this.#run(deed.desk, deed.rules, options);
      if (deed.kind === "opened") await this.#audit(deed.name, deed.desk, deed.rules, options);
    }
  }

  async #run(desk: Desk, rules: readonly Rule[], options?: Options): Promise<Book> {
    const book = await this.#book(desk.study);
    const missing = rules.filter((rule) => !book.results.has(nameOf(rule)));
    if (missing.length === 0) return book;
    const [engine, market] = await Promise.all([this.engine(), this.market(desk.place, options)]);
    options?.signal?.throwIfAborted();
    this.#note(desk, missing);
    const answer = await engine.run(
      { study: book.study, market: market.id, rules: missing, costs: COSTS },
      options,
    );
    for (const run of answer.rules) {
      const name = nameOf(run.rule);
      book.curves.delete(name);
      book.curves.set(name, run);
      book.results.set(name, {
        ...run,
        gross: { ...run.gross, capital: EMPTY },
        net: { ...run.net, capital: EMPTY },
      });
      if (book.curves.size > CURVES) {
        const oldest = book.curves.keys().next();
        if (oldest.done !== true) book.curves.delete(oldest.value);
      }
    }
    return book;
  }

  #note(desk: Desk, rules: readonly Rule[]): void {
    const known = new Set(
      this.#deeds.flatMap((deed) =>
        deed.kind === "tried" && deed.desk.study === desk.study ? deed.rules.map(nameOf) : [],
      ),
    );
    const fresh = rules.filter((rule) => !known.has(nameOf(rule)));
    if (fresh.length > 0) this.#deeds.push({ kind: "tried", desk, rules: fresh });
  }

  #book(name: string): Promise<Book> {
    const known = this.#books.get(name);
    if (known !== undefined) return known;
    const book = this.engine().then(async (engine) => ({
      study: await engine.openStudy(),
      results: new Map<string, RunOfRule>(),
      curves: new Map<string, RunOfRule>(),
    }));
    this.#books.set(name, book);
    book.catch(() => this.#books.delete(name));
    return book;
  }
}

function found(results: ReadonlyMap<string, RunOfRule>, rule: Rule): RunOfRule {
  const run = results.get(nameOf(rule));
  if (run === undefined) throw new LabError("worker-failed");
  return run;
}

/** The same for the same prices. */
export const placeName = (place: Place): string =>
  place.kind === "made" ? JSON.stringify(place.world) : `file ${place.id}`;
const marketName = (place: Place) => `market ${placeName(place)}`;

/** The same engine, but `sign` is called whenever it reports progress or answers. */
function overheard(engine: Engine, sign: () => void): Engine {
  const options = (given: Options = {}): Options => ({
    ...given,
    onProgress: (progress) => {
      sign();
      given.onProgress?.(progress);
    },
  });
  const heard = <T>(answer: Promise<T>): Promise<T> => answer.finally(sign);
  return {
    openStudy: () => heard(engine.openStudy()),
    count: (study, market) => heard(engine.count(study, market)),
    makeMarket: (world, given) => heard(engine.makeMarket(world, options(given))),
    truth: (market) => heard(engine.truth(market)),
    readCsv: (file, name, given) => heard(engine.readCsv(file, name, options(given))),
    run: (request, given) => heard(engine.run(request, options(given))),
    race: (request, given) => heard(engine.race(request, options(given))),
    luck: (request, given) => heard(engine.luck(request, options(given))),
    lookAhead: (request, given) => heard(engine.lookAhead(request, options(given))),
    audit: (request, given) => heard(engine.audit(request, options(given))),
    forecast: () => heard(engine.forecast()),
    forget: (market) => heard(engine.forget(market)),
    close: () => {
      engine.close();
    },
  };
}

interface Watch {
  /** One worker answers all questions, one after the other. So a question also waits while another
   * one is worked on, and only silence towards everybody means that the worker is gone. */
  readonly lab?: Lab;
  readonly onProgress?: (progress: Progress) => void;
}

/** Run a question, and give up if the worker is silent for too long. */
export function watched<T>(
  ask: (options: Options) => Promise<T>,
  outer: AbortSignal,
  { lab, onProgress }: Watch = {},
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const inner = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const wait = () => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        reject(new LabError("worker-timeout"));
        inner.abort();
      }, PATIENCE);
    };
    const deafen = lab?.listen(() => {
      if (!inner.signal.aborted) wait();
    });
    const stop = () => {
      deafen?.();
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
        deafen?.();
        clearTimeout(timer);
        outer.removeEventListener("abort", stop);
      });
  });
}
