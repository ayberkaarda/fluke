/** Asks the questions of whole studies through the interface that the page uses. */
import type { Engine, Judgement } from "../src/engine/api.ts";
import { Comparison, type Outcome } from "./compare.ts";
import type { Golden } from "./golden.ts";

export async function compareStudies(golden: Golden, engine: Pick<Engine, "openStudy" | "makeMarket" | "audit">): Promise<Outcome> {
  const to = new Comparison();
  for (const { name, audits } of golden.studies) {
    const study = await engine.openStudy();
    for (const [i, { world, rules, costs, openFinal, answer }] of audits.entries()) {
      const at = `${name}[${String(i)}]`;
      const { id: market } = await engine.makeMarket(world);
      const { verdict, count } = await engine.audit({ study, market, rules, costs, openFinal });
      to.exact(`${at}.trials`, answer.trials, count.trials);
      const { steps, methods, effectiveTrials, finalKnown, finalEarlier, ...plain } = answer.verdict;
      to.exact(at, plain, verdict);
      to.near(`${at}.steps`, steps, verdict.steps);
      if (!methods) continue;
      const found = verdict as Judgement;
      to.near(`${at}.effectiveTrials`, effectiveTrials, found.effectiveTrials);
      // The browser also tells what is known of an opening that it only remembers. Python does not.
      if (openFinal) to.exact(`${at}.final`, [finalKnown, finalEarlier], [found.final?.known, found.final?.earlier]);
      to.exact(`${at}.methods`, methods.map((one) => one.name), found.methods.map((one) => one.name));
      for (const [m, method] of methods.entries()) {
        const { value, ...rest } = method;
        const counted = method.name === "reality check" || method.name === "probability of overfitting";
        to[counted ? "exact" : "near"](`${at}.${method.name}`, value, found.methods[m]?.value);
        to.exact(`${at}.${method.name}`, rest, found.methods[m]);
      }
    }
  }
  return to.outcome;
}
