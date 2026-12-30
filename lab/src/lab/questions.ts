import type {
  AuditResult,
  HonestRule,
  Judgement,
  LookAheadReport,
  LuckResult,
  MarketInfo,
  Options,
  Path,
  Rule,
  RunOfRule,
  Verdict,
} from "../engine/api.ts";
import { COSTS, type Desk, type Lab, type Place } from "./lab.ts";
import { distinct, honest, nameOf } from "./rules.ts";

export const WORLDS = 1000;

/** What the check for look-ahead found, and the rule as it is without the future. */
export interface Checked {
  readonly market: MarketInfo;
  readonly report: LookAheadReport;
  /** Without costs, with only the bars that were known. */
  readonly known: Path;
  readonly paid: Path;
  readonly leak: LeakStory | null;
}

/**
 * Twelve decisions up to one that the future changed, 1 for a rise and -1 for a fall: of the rule
 * with all prices, and of the same rule when the prices end on that day.
 */
export interface LeakStory {
  /** Counted from 1. */
  readonly day: number;
  readonly withFuture: readonly number[];
  readonly without: readonly number[];
}

export interface Opened {
  readonly fresh: Path | null;
  readonly verdict: Verdict;
  /** Counted tries of the study. */
  readonly trials: number;
  /** Whether these new data had been opened before. */
  readonly again: boolean;
}

export const total = (path: Path): number => path.metrics.totalReturn;

/** What was held during bar t, from the capital without costs and the prices. */
export function held(path: Path, closes: Float64Array, bar: number): number {
  const now = closes[bar];
  const next = closes[bar + 1];
  const before = path.capital[bar];
  const after = path.capital[bar + 1];
  if (now === undefined || next === undefined || before === undefined || after === undefined) return 0;
  const move = next / now - 1;
  return move === 0 || before === 0 ? 0 : (after / before - 1) / move;
}

/** How often a rule changed what it held. Read from the curve without costs. */
export function changes(path: Path, closes: Float64Array): number {
  let count = 0;
  let last = 0;
  for (let bar = 0; bar + 1 < path.capital.length; bar++) {
    const now = closes[bar + 1] === closes[bar] ? last : Math.round(held(path, closes, bar));
    if (now !== last) count++;
    last = now;
  }
  return count;
}

/**
 * The engine also finds a leak by inventing other later prices, and then the real decisions of that
 * day may agree. So the story is told on a day from there on where they do not, best with a rise
 * against a fall. A rule that peeks has the decision of tomorrow on each day but the last one,
 * where it has none but its own. So with the prices cut, only the last decision is another one.
 */
export function leakStory(claimed: Path, known: Path, closes: Float64Array, first: number): LeakStory {
  const side = (path: Path, bar: number) => Math.sign(Math.round(held(path, closes, bar)));
  const bars = Array.from({ length: closes.length - 1 }, (_, bar) => bar).filter(
    (bar) => closes[bar + 1] !== closes[bar] && side(claimed, bar) !== side(known, bar),
  );
  const later = bars.filter((bar) => bar >= first);
  const bar = later.find((one) => side(claimed, one) * side(known, one) < 0) ?? later[0] ?? bars[0];
  if (bar === undefined) throw new Error("No decision shows the leak");
  const from = Math.max(0, bar - 11);
  const withFuture = Array.from({ length: bar - from + 1 }, (_, i) => side(claimed, from + i));
  return { day: bar + 1, withFuture, without: [...withFuture.slice(0, -1), side(known, bar)] };
}

/** Look for look-ahead, and run the rule without the future. That run is a try as well. */
export async function check(lab: Lab, desk: Desk, honestDesk: Desk, rule: Rule, options: Options): Promise<Checked> {
  const engine = await lab.engine();
  const market = await lab.market(desk.place, options);
  const [claimed] = await lab.results(desk, [rule], options);
  // A rule with the mistake goes to the audit as it is, which has to refuse it. The verdict is then
  // asked about the same rule without the mistake, in `open`.
  const report =
    rule.peek === true
      ? (await engine.audit({ study: await lab.study(desk.study), market: market.id, rules: [rule], costs: COSTS, openFinal: false }, options)).lookAhead
      : await engine.lookAhead({ market: market.id, rules: [rule] }, options);
  if (report === null) throw new Error("The audit did not look for look-ahead");
  const [clean] = await lab.results(honestDesk, [honest(rule)], options);
  if (claimed === undefined || clean === undefined) throw new Error("A run gave no result");
  const first = report.first;
  return {
    market,
    report,
    known: clean.gross,
    paid: clean.net,
    leak: first === null ? null : leakStory(claimed.gross, clean.gross, market.searchCloses, first.bar),
  };
}

/**
 * Open the new data and ask for the verdict. The verdict is about the best of all tries. If the
 * shown rule is another one, it is judged alone; all tries of the study still count.
 */
export async function open(lab: Lab, desk: Desk, rule: Rule, tried: readonly Rule[], options: Options): Promise<Opened> {
  const engine = await lab.engine();
  const market = await lab.market(desk.place, options);
  const study = await lab.study(desk.study);
  const wanted = honest(rule);
  const all = distinct(tried.map(honest));
  await lab.results(desk, all, options);
  const ask = (rules: readonly HonestRule[], openFinal: boolean): Promise<AuditResult> =>
    engine.audit({ study, market: market.id, rules, costs: COSTS, openFinal }, options);
  const closed = await ask(all, false);
  const isBest = closed.verdict.kind === "judgement" && nameOf(closed.verdict.rule) === nameOf(wanted);
  const answer = await ask(isBest ? all : [wanted], true);
  const final = answer.verdict.kind === "judgement" ? answer.verdict.final : null;
  return {
    fresh: answer.curves?.fresh ?? null,
    verdict: answer.verdict,
    trials: answer.count.trials,
    again: final !== null && !final.isNew,
  };
}

export async function luckOf(
  lab: Lab,
  place: Place,
  tried: readonly Rule[],
  period: "search" | "final",
  options: Options,
): Promise<LuckResult> {
  const engine = await lab.engine();
  const market = await lab.market(place, options);
  return engine.luck(
    { market: market.id, rules: distinct(tried.map(honest)), costs: COSTS, worlds: WORLDS, period },
    options,
  );
}

/** Whether the methods that decide contradict each other. */
export function isSplit(judgement: Judgement): boolean {
  const against = judgement.methods.filter((one) => one.decides).map((one) => one.againstLuck);
  return against.includes(true) && against.includes(false);
}

/**
 * What a method that is only shown says, if it contradicts all that decide. It must be told next to
 * the verdict: a result that looks clearer than it is would be a lie.
 */
export function dissent(judgement: Judgement): "luck" | "beyond" | null {
  if (isSplit(judgement)) return null;
  const beyond = judgement.conclusion === "not explained by luck alone";
  const other = judgement.methods.find((one) => !one.decides && one.againstLuck !== beyond);
  return other === undefined ? null : beyond ? "luck" : "beyond";
}

/** The brightest of these results before any check, as somebody who searches would choose it. */
export function brightest(runs: readonly RunOfRule[]): RunOfRule | undefined {
  return runs.reduce<RunOfRule | undefined>(
    (best, run) => (best === undefined || total(run.gross) > total(best.gross) ? run : best),
    undefined,
  );
}

export function above(values: ArrayLike<number>, value: number): number {
  let count = 0;
  for (let i = 0; i < values.length; i++) if ((values[i] ?? 0) > value) count++;
  return count;
}

export function middle(values: Float64Array): number {
  const sorted = values.toSorted();
  return sorted[Math.floor(sorted.length / 2)] ?? 0;
}
