import type {
  Costs,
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
import { distinct, honest } from "./rules.ts";

export const WORLDS = 1000;

/** What the check for look-ahead found, and the rule as it is without the future. */
export interface Checked {
  readonly market: MarketInfo;
  readonly report: LookAheadReport;
  /** Without costs, with only the bars that were known. */
  readonly known: Path;
  readonly paid: Path;
  readonly leak: LeakStory | null;
  /** Tries that the engine counts so far. */
  readonly trials: number;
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

/** The verdict, and the curves of the rule that it is about. */
export interface Opened {
  readonly rule: HonestRule | null;
  readonly claimed: Path | null;
  readonly paid: Path | null;
  readonly fresh: Path | null;
  readonly verdict: Verdict;
  /** Whether nobody had looked at these new data before. */
  readonly isNew: boolean;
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

/**
 * The rules that a verdict can be about: all that were tried without the mistake, and `rule` without
 * it. Those that peek stay counted, but none of them can be judged.
 */
export function candidates(tried: readonly Rule[], rule: Rule): readonly HonestRule[] {
  return distinct([...tried.filter((one): one is HonestRule => one.peek !== true), honest(rule)]);
}

/** Look for look-ahead, and run the rules without the future. These runs are tries as well. */
export async function check(
  lab: Lab,
  desk: Desk,
  rule: Rule,
  judged: readonly HonestRule[],
  options: Options,
): Promise<Checked> {
  const engine = await lab.engine();
  const market = await lab.market(desk.place, options);
  const claimed = await lab.result(desk, rule, options);
  // A rule with the mistake goes to the audit as it is, which has to refuse it. The verdict is then
  // asked about the rules without the mistake, in `open`.
  const report =
    rule.peek === true
      ? (await engine.audit({ study: await lab.study(desk.study), market: market.id, rules: [rule], costs: COSTS, openFinal: false }, options)).lookAhead
      : await engine.lookAhead({ market: market.id, rules: [rule] }, options);
  if (report === null) throw new Error("The audit did not look for look-ahead");
  await lab.results(desk, judged, options);
  const clean = await lab.result(desk, honest(rule), options);
  const first = report.first;
  return {
    market,
    report,
    known: clean.gross,
    paid: clean.net,
    leak: first === null ? null : leakStory(claimed.gross, clean.gross, market.searchCloses, first.bar),
    trials: await lab.count(desk, options),
  };
}

/** Open the new data and ask for the verdict. The engine chooses the rule that it is about: the one
 * with the highest Sharpe ratio after costs. */
export async function open(
  lab: Lab,
  desk: Desk,
  judged: readonly HonestRule[],
  options: Options,
): Promise<Opened> {
  const { verdict, curves } = await lab.open(desk, judged, options);
  return {
    rule: verdict.kind === "judgement" ? verdict.rule : null,
    claimed: curves?.claimed ?? null,
    paid: curves?.paid ?? null,
    fresh: curves?.fresh ?? null,
    verdict,
    isNew: verdict.kind === "judgement" && verdict.final?.isNew === true,
  };
}

export const FREE: Costs = { fee: 0, spread: 0, slippage: 0 };

export async function luckOf(
  lab: Lab,
  place: Place,
  tried: readonly Rule[],
  period: "search" | "final",
  options: Options,
  costs: Costs = COSTS,
): Promise<LuckResult> {
  const engine = await lab.engine();
  const market = await lab.market(place, options);
  return engine.luck(
    {
      market: market.id,
      rules: distinct(tried.map(honest)),
      costs,
      worlds: WORLDS,
      period,
    },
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

/** The one that a verdict would be about, as far as can be said before it. */
export function strongest(runs: readonly RunOfRule[]): RunOfRule | undefined {
  return runs.reduce<RunOfRule | undefined>(
    (best, run) => (best === undefined || run.net.metrics.sharpe > best.net.metrics.sharpe ? run : best),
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
