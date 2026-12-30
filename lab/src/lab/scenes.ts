import type { HonestRule, Rule, World } from "../engine/api.ts";
import { crossings, peeking } from "./rules.ts";

/*
 * Which markets the lab shows. Only settings and seeds stand here, never a result: every number on
 * the page is computed from them.
 */

export const OLD_RETURNS = 756;
export const NEW_RETURNS = 504;
export const MONTH = 21;
export const TRIES = 84;

const world = (seed: number, signal?: World["signal"]): World => ({
  weather: "random-walk",
  seed,
  searchReturns: OLD_RETURNS,
  finalReturns: NEW_RETURNS,
  volatility: 0.011,
  ...(signal === undefined ? {} : { signal }),
});

export interface Scene {
  readonly world: World;
  readonly tried: readonly Rule[];
}

/*
 * The first three markets are picked, and the page says so. The searches went through the seeds
 * 1 to 999 for the first rule, 2000 to 2059 for the second one and 1 to 59 for the race. Wanted
 * were a rule that loses much of its return in each step, a rule that every method that decides
 * calls more than luck, and a winner that falls back into the crowd. In the first two, the rule that
 * looks best at first is also the one that the verdict is about. The market of the builder was taken
 * without a look at it.
 */

/** The first screen: the best of 84 rules that peek, in a market without a signal. */
export const LUCKY: Scene = {
  world: world(21),
  tried: crossings(TRIES).map(peeking),
};

/** The second rule: the same search without the mistake, in a market with a signal. */
export const SKILLED: Scene = {
  world: world(2018, { kind: "momentum", bars: 60, sharpe: 2 }),
  tried: crossings(TRIES),
};

export const BUILDER: World = world(7001);

export const RACE_SEED = 2;
export const RACERS = 1000;

/** A race opens the new data of its market for everybody. So it never runs in a market in which the
 * page asks for a verdict. */
export const raceWorld = (seed: number): World => world(VERDICTS.has(seed) ? seed + 100_000 : seed);
export const racers = (seed: number): readonly HonestRule[] => coins(RACERS, seed + 5000);

function coins(count: number, seed: number): readonly HonestRule[] {
  return Array.from({ length: count }, (_, coin) => ({ family: "coin-flips", hold: MONTH, seed, coin }) as const);
}

/** Five markets for the guess: how many tries, and whether there is a signal. */
export const ROUNDS: readonly Scene[] = [
  { world: world(1014), tried: coins(200, 701014) },
  { world: world(2022, { kind: "momentum", bars: 40, sharpe: 2.4 }), tried: [{ family: "momentum", bars: 40 }] },
  { world: world(3118), tried: coins(1000, 703118) },
  { world: world(4001, { kind: "momentum", bars: 20, sharpe: 0.9 }), tried: crossings(100) },
  { world: world(5103), tried: coins(20, 705103) },
];

const VERDICTS: ReadonlySet<number> = new Set(
  [LUCKY.world, SKILLED.world, BUILDER, ...ROUNDS.map((round) => round.world)].map(({ seed }) => seed),
);
