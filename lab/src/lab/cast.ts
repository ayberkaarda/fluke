import type { Coverage, ForecastData } from "../engine/api.ts";

/*
 * What the page says about the forecast. Every headline follows the published numbers, also where
 * they are bad for the model.
 */

/** The goal for a promise of 90 in 100. The words and the yellow field of the chart both use it. */
export const GOAL = { low: 0.88, high: 0.92 } as const;
/** A difference that luck alone shows in one of twenty cases, asked in one direction. */
const CLEAR = 1.645;

export type Kept = "in" | "under" | "over";

export function keptOf({ kept, periods }: Coverage): Kept | null {
  if (periods === 0) return null;
  const share = kept / periods;
  return share < GOAL.low ? "under" : share > GOAL.high ? "over" : "in";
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
