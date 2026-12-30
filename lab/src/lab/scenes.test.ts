import { expect, test } from "vitest";
import { Lab as EngineLab } from "../engine/lab.ts";
import type { Pulse } from "../engine/pulse.ts";
import { COSTS } from "./lab.ts";
import { brightest, strongest } from "./questions.ts";
import { distinct, honest, nameOf } from "./rules.ts";
import {
  BUILDER,
  LUCKY,
  RACE_SEED,
  raceWorld,
  ROUNDS,
  SKILLED,
  type Scene,
} from "./scenes.ts";

/** The whole engine, without its worker. */
const quiet = {
  tell: () => undefined,
  beat: () => Promise.resolve(),
} as unknown as Pulse;

async function verdictOf({ world, tried }: Scene) {
  const lab = new EngineLab();
  const study = lab.openStudy();
  const market = lab.makeMarket(world).id;
  const { rules: searched } = await lab.run(
    { study, market, rules: tried, costs: COSTS },
    quiet,
  );
  const rules = distinct(tried.map(honest));
  const { rules: clean } = await lab.run(
    { study, market, rules, costs: COSTS },
    quiet,
  );
  const { verdict } = await lab.audit(
    { study, market, rules, costs: COSTS, openFinal: true },
    quiet,
  );
  if (verdict.kind !== "judgement") throw new Error(verdict.reason);
  return { searched, clean, verdict };
}

test("the lessons show the rule that the engine judges, among all that were tried", async () => {
  for (const [scene, conclusion, trials] of [
    [LUCKY, "consistent with luck", 168],
    [SKILLED, "not explained by luck alone", 84],
  ] as const) {
    const { searched, verdict } = await verdictOf(scene);
    const shown = brightest(searched);
    expect(shown && nameOf(honest(shown.rule))).toBe(nameOf(verdict.rule));
    expect(verdict).toMatchObject({
      conclusion,
      trials,
      final: { isNew: true },
    });
  }
});

test("the game shows the rule that the engine judges", async () => {
  for (const round of ROUNDS) {
    const { clean, verdict } = await verdictOf(round);
    const shown = strongest(clean);
    expect(shown && nameOf(shown.rule)).toBe(nameOf(verdict.rule));
  }
});

test("no race opens the new data of a market that waits for a verdict", () => {
  const seeds = [
    LUCKY.world,
    SKILLED.world,
    BUILDER,
    ...ROUNDS.map(({ world }) => world),
  ].map(({ seed }) => seed);
  for (const seed of seeds) expect(seeds).not.toContain(raceWorld(seed).seed);
  expect(raceWorld(RACE_SEED).seed).toBe(RACE_SEED);
});
