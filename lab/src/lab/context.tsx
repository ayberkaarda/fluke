import { createContext, Fragment, type ReactNode, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { Options, Progress } from "../engine/api.ts";
import { fill, type Key, type Locale, messages, pieces, type Values } from "../messages/index.ts";
import { type Format, formatFor } from "./format.ts";
import { type Lab, LabError, watched } from "./lab.ts";
import type { PlaceName } from "./route.ts";

/** Where a race stands. The time runs outside of React. */
export interface Clock {
  time: number;
  /** Seconds left to look at the winner. */
  wait: number;
}

/** What a place finds again when the visitor comes back to it without an address of its own. */
export interface Visit {
  race?: {
    readonly seed: number;
    readonly look: "crowd" | "paths";
    readonly clock: Clock;
  };
  week?: number;
}

export interface Page {
  readonly lab: Lab;
  readonly locale: Locale;
  /** Changes when the worker was started again, so that everything is asked anew. */
  readonly round: number;
  readonly restart: () => void;
  readonly visit: Visit;
  /** Whether the visitor has done anything yet. Before that no heading takes the focus. */
  readonly touched: { readonly current: boolean };
  readonly go: (place: PlaceName, query?: Readonly<Record<string, string>>) => void;
  /** Keep the state of a place in the address without a new entry in the history. */
  readonly note: (query: Readonly<Record<string, string>>) => void;
}

const Context = createContext<Page | null>(null);
export const PageProvider = Context.Provider;

export function usePage(): Page {
  const page = useContext(Context);
  if (page === null) throw new Error("usePage needs a PageProvider");
  return page;
}

export interface Words extends Format {
  readonly locale: Locale;
  readonly t: (key: Key, values?: Values) => string;
  /** The same as nodes. What is filled in keeps together on one line and has even figures. */
  readonly rich: (key: Key, values: Values) => ReactNode;
}

export function wordsFor(locale: Locale): Words {
  const text = messages[locale];
  return {
    ...formatFor(locale),
    locale,
    t: (key, values) => fill(text[key], values),
    rich: (key, values) =>
      pieces(text[key]).map((piece, i) =>
        piece.hole ? (
          <span key={i} className="num">
            {values[piece.text]}
          </span>
        ) : (
          <Fragment key={i}>{piece.text}</Fragment>
        ),
      ),
  };
}

export function useWords(): Words {
  const { locale } = usePage();
  return useMemo(() => wordsFor(locale), [locale]);
}

const QUIET = "(prefers-reduced-motion: reduce)";

export function useStill(): boolean {
  const [still, setStill] = useState(() => matchMedia(QUIET).matches);
  useEffect(() => {
    const query = matchMedia(QUIET);
    const change = () => {
      setStill(query.matches);
    };
    query.addEventListener("change", change);
    return () => {
      query.removeEventListener("change", change);
    };
  }, []);
  return still;
}

/** Follow the address if it changes while the place is open. */
export function useAddress(
  query: Readonly<Record<string, string>>,
  follow: (query: Readonly<Record<string, string>>) => void,
): void {
  const last = useRef(query);
  const latest = useRef(follow);
  latest.current = follow;
  useEffect(() => {
    if (last.current === query) return;
    last.current = query;
    latest.current(query);
  }, [query]);
}

export interface Asked<T> {
  /** The answer to the current question. With `keepOld`, the one before while a new one is on its way. */
  readonly value: T | null;
  readonly current: boolean;
  readonly error: LabError | null;
  readonly progress: Progress | null;
  /** Nothing came for 400 ms, so say that something is going on. */
  readonly slow: boolean;
}

export const SLOW = 400;

const NOTHING = { value: null, current: false, error: null, progress: null, slow: false } as const;

/**
 * Ask the engine whenever `question` changes. A question that is no longer needed is cancelled.
 * Null asks nothing.
 */
export function useAsk<T>(
  question: string | null,
  ask: (lab: Lab, options: Options) => Promise<T>,
  settings: { readonly keepOld?: boolean; readonly delay?: number } = {},
): Asked<T> {
  const { lab, round } = usePage();
  const [state, setState] = useState<Asked<T> & { readonly question: string | null }>({ ...NOTHING, question: null });
  const latest = useRef(ask);
  latest.current = ask;
  const name = question === null ? null : `${String(round)} ${question}`;
  const delay = settings.delay ?? 0;

  useEffect(() => {
    if (name === null) return;
    const control = new AbortController();
    const set = (change: Partial<Asked<T>>) => {
      if (!control.signal.aborted)
        setState((old) => ({
          ...(old.question === name ? old : { ...NOTHING, value: old.value }),
          ...change,
          question: name,
        }));
    };
    const slow = setTimeout(() => {
      set({ slow: true });
    }, SLOW);
    const begin = setTimeout(() => {
      watched(
        (options) => latest.current(lab, options),
        control.signal,
        {
          lab,
          onProgress: (progress) => {
            set({ progress });
          },
        },
      )
        .then(
          (value) => {
            set({ value, current: true, error: null, slow: false });
          },
          (cause: unknown) => {
            const error = cause instanceof LabError ? cause : new LabError("worker-failed", { cause });
            set({ value: null, error, slow: false });
          },
        )
        .finally(() => {
          clearTimeout(slow);
        });
    }, delay);
    return () => {
      control.abort();
      clearTimeout(slow);
      clearTimeout(begin);
    };
  }, [name, lab, delay]);

  if (name === null) return NOTHING;
  if (state.question === name) return settings.keepOld === true || state.current ? state : { ...state, value: null };
  return settings.keepOld === true ? { ...NOTHING, value: state.value } : NOTHING;
}
