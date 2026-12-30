import type { Coverage, ForecastData } from "../engine/api.ts";

/*
 * What the page says about the forecast. Every headline follows the published numbers, also where
 * they are bad for the model.
 */

/** The goal for a promise of 90 in 100, in whole percent as the page shows it. */
export const GOAL = { low: 88, high: 92 } as const;
/** A difference that luck alone shows in one of twenty cases, asked in one direction. */
const CLEAR = 1.645;

export type Kept = "in" | "under" | "over";

export function keptOf({ kept, periods }: Coverage): Kept | null {
  if (periods === 0) return null;
  const share = Math.round((100 * kept) / periods);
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

export type Silence = "helps" | "hurts" | "unclear" | "never" | "always";

/**
 * Whether the model is right more often where it had an opinion than where it had none and was
 * forced to answer. `forced` is about all periods.
 */
export function silenceOf(opinions: Answers, forced: Answers): Silence {
  if (opinions.answered === 0) return "always";
  const others = { answered: forced.answered - opinions.answered, right: forced.right - opinions.right };
  if (others.answered <= 0) return "never";
  if (others.right < 0 || others.right > others.answered) return "unclear";
  const all = forced.right / forced.answered;
  const error = Math.sqrt(all * (1 - all) * (1 / opinions.answered + 1 / others.answered));
  if (error === 0) return "unclear";
  const distance = (opinions.right / opinions.answered - others.right / others.answered) / error;
  return distance >= CLEAR ? "helps" : distance <= -CLEAR ? "hurts" : "unclear";
}
