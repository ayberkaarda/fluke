import type { Coverage, ForecastData } from "../engine/api.ts";

/*
 * What the page says about the forecast. Every headline follows the published numbers, also where
 * they are bad for the model.
 */

/** The goal for a promise of 90 in 100. The words and the yellow field of the chart both use it. */
export const GOAL = { low: 0.88, high: 0.92 } as const;
/** A difference that luck alone shows in one of twenty cases, asked in one direction. */
const CLEAR = 1.645;
/** The same, asked in both directions. */
const CLEAR_BOTH = 1.96;

export type Kept = "in" | "under" | "over";

export function keptOf({ kept, periods }: Coverage): Kept | null {
  if (periods === 0) return null;
  const share = kept / periods;
  return share < GOAL.low ? "under" : share > GOAL.high ? "over" : "in";
}

/** How far a promise was missed, in standard errors. Below 0 it was kept too seldom. */
function missOf({ promised, kept, periods }: Coverage): number {
  const error = Math.sqrt(periods * promised * (1 - promised));
  return error === 0 ? 0 : (kept - periods * promised) / error;
}

export type Direction = "under" | "over" | "both";

export interface HowFar {
  readonly answer: Kept | "almost" | "unknown";
  /** The promises over all periods that were clearly missed. Null if there is none. */
  readonly missed: { readonly direction: Direction; readonly worst: Coverage } | null;
  /** The kinds of periods in which 90 in 100 misses the goal. */
  readonly apart: readonly Coverage[];
}

/**
 * The answer to "how far". The range of 90 in 100 over all periods has to reach the goal, or the
 * answer says in which direction it does not. A plain yes also needs that no promise over all
 * periods, at any level, is 1.96 standard errors or more away, and that no kind of period misses
 * the goal. If only that is wrong, the answer is "almost". docs/methods/models.md has this rule, too.
 */
export function howFar(coverage: readonly Coverage[]): HowFar {
  const isMain = ({ promised }: Coverage) => Math.abs(promised - 0.9) < 1e-9;
  const all = coverage.filter(({ regime }) => regime === "all");
  const missed = all.filter((one) => Math.abs(missOf(one)) >= CLEAR_BOTH);
  const worst = missed.toSorted((a, b) => Math.abs(missOf(b)) - Math.abs(missOf(a)))[0];
  const under = missed.filter((one) => missOf(one) < 0).length;
  const apart = coverage.filter((one) => one.regime !== "all" && isMain(one) && !["in", null].includes(keptOf(one)));
  const main = all.find(isMain);
  const kept = (main === undefined ? null : keptOf(main)) ?? "unknown";
  return {
    answer: kept === "in" && (worst !== undefined || apart.length > 0) ? "almost" : kept,
    missed:
      worst === undefined
        ? null
        : { direction: under === missed.length ? "under" : under === 0 ? "over" : "both", worst },
    apart,
  };
}

type Answers = ForecastData["opinions"];

/** Whether the direction was right more often than a coin would be, beyond luck. */
export function beatsCoin({ answered, right }: Answers): boolean {
  return answered > 0 && (right - answered / 2) / Math.sqrt(answered / 4) >= CLEAR;
}

export type Way = "none" | "no" | "rarely" | "often";

export function wayOf(opinions: Answers, periods: number): Way {
  if (opinions.answered === 0) return "none";
  if (!beatsCoin(opinions)) return "no";
  return opinions.answered < periods / 2 ? "rarely" : "often";
}

export type Silence = "more" | "less" | "unclear" | "never" | "always" | "unknown";

/** The periods in which the model had no opinion and was forced to answer. `forced` is about all
 * periods. Null if there are none, or if the numbers cannot belong together. */
export function restOf(opinions: Answers, forced: Answers): Answers | null {
  const rest = {
    answered: forced.answered - opinions.answered,
    right: forced.right - opinions.right,
  };
  return rest.answered <= 0 || rest.right < 0 || rest.right > rest.answered ? null : rest;
}

/**
 * Whether the model was right more often where it had an opinion than in the other periods. These
 * are different periods, so this is a difference between them and no effect of the silence.
 */
export function silenceOf(opinions: Answers, forced: Answers | undefined): Silence {
  if (opinions.answered === 0) return "always";
  if (forced === undefined) return "unknown";
  if (forced.answered === opinions.answered) return "never";
  const rest = restOf(opinions, forced);
  if (rest === null) return "unknown";
  const all = forced.right / forced.answered;
  const error = Math.sqrt(all * (1 - all) * (1 / opinions.answered + 1 / rest.answered));
  if (error === 0) return "unclear";
  const distance = (opinions.right / opinions.answered - rest.right / rest.answered) / error;
  return distance >= CLEAR ? "more" : distance <= -CLEAR ? "less" : "unclear";
}
