/** Asks the questions of whole studies through the interface that the page uses. */
import type { Engine, Judgement, Verdict, World } from "../src/engine/api.ts";
import { Comparison, type Outcome } from "./compare.ts";
import type { Golden, ShortAnswer } from "./golden.ts";
import { fileOf } from "./recipe.ts";

export type Asked = Pick<Engine, "openStudy" | "makeMarket" | "readCsv" | "audit" | "close">;

/** These come from counting, so they are the same to the last bit. */
const COUNTED = ["reality check", "probability of overfitting"];

/** Each study needs an engine of its own, as in a page that was just loaded: an engine remembers
 * what was tried, and the ledger of each study in Python is empty at first. */
export async function compareStudies(golden: Golden, connect: () => Asked): Promise<Outcome> {
  const to = new Comparison();
  for (const { name, audits } of golden.studies) {
    const engine = connect();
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
        to[COUNTED.includes(method.name) ? "exact" : "near"](`${at}.${method.name}`, value, found.methods[m]?.value);
        to.exact(`${at}.${method.name}`, rest, found.methods[m]);
      }
    }
    engine.close();
  }
  return to.outcome;
}

/** The random questions, about made-up markets and about files. */
export async function compareRandomStudies(golden: Golden, connect: () => Asked): Promise<Outcome> {
  const to = new Comparison();
  for (const [s, { markets, audits }] of golden["random-studies"].entries()) {
    const engine = connect();
    const study = await engine.openStudy();
    for (const [i, { market: number, rules, costs, openFinal, answer }] of audits.entries()) {
      const at = `random-studies[${String(s)}][${String(i)}]`;
      const given = markets[number]!;
      const read = "kind" in given ? await engine.readCsv(new Blob([fileOf(given)]), "own.csv") : null;
      if (read?.kind === "refused") throw new Error(`${at}: ${JSON.stringify(read.problems)}`);
      const { id: market } = read ? read.market : await engine.makeMarket(given as World);
      const { verdict, count } = await engine.audit({ study, market, rules, costs, openFinal });
      const { after, methods, effectiveTrials, ...plain } = answer;
      const found = short(verdict);
      to.exact(at, plain, { ...found, trials: count.trials });
      to.near(`${at}.after`, after, found.after);
      if (!methods) continue;
      to.near(`${at}.effectiveTrials`, effectiveTrials, found.effectiveTrials);
      to.exact(`${at}.methods`, methods.map(([name]) => name), found.methods?.map(([name]) => name));
      for (const [m, [name, value]] of methods.entries())
        to[COUNTED.includes(name) ? "exact" : "near"](`${at}.${name}`, value, found.methods?.[m]?.[1]);
    }
    engine.close();
  }
  return to.outcome;
}

function short(verdict: Verdict): Omit<ShortAnswer, "trials"> {
  const after = verdict.steps.map((step) => step.after && step.after.value);
  if (verdict.kind === "no-verdict") return { reason: verdict.reason, after };
  const { conclusion, variant, methods, effectiveTrials, final } = verdict;
  return {
    conclusion, variant, after, effectiveTrials,
    methods: methods.map(({ name, value }) => [name, value]),
    // The browser also tells what is known of an opening that it only remembers. Python does not.
    final: final?.now ? [final.known, final.earlier] : [null, null],
  };
}
