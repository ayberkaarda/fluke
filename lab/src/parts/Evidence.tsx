import { useCallback, useRef } from "react";
import { Chart } from "../charts/Chart.tsx";
import { type CurveView, drawCurve } from "../charts/curve.ts";
import { drawPile } from "../charts/pile.ts";
import type { Stage } from "../charts/stage.ts";
import type { LuckResult, MarketInfo, Rule } from "../engine/api.ts";
import { useStill, useWords, type Words } from "../lab/context.tsx";
import { above, total } from "../lab/questions.ts";
import { NEW_RETURNS } from "../lab/scenes.ts";
import { settings } from "../lab/rules.ts";
import type { Pictured, StudyView } from "../lab/useStudy.ts";

/** How long old and new data are, in words. Made-up markets have three and two years. */
export function spans(market: MarketInfo | null, { t, num }: Words): readonly [string, string] {
  if (market === null || market.source === "synthetic")
    return [t("span.years", { n: num(3) }), t("span.years", { n: num(2) })];
  const key = daily(market) ? "span.days" : "span.prices";
  return [t(key, { n: num(market.searchReturns + 1) }), t(key, { n: num(market.finalReturns) })];
}

/** Prices of days, and not of hours. */
export function daily(market: MarketInfo): boolean {
  return market.barsPerYear < 400 && market.barsPerYear > 200;
}

/** The end of the names of texts that speak of days. Prices by the hour are counted in bars. */
export function unitOf(market: MarketInfo | null): "" | ".bar" {
  return market === null || market.source === "synthetic" || daily(market) ? "" : ".bar";
}

/** The picture of luck that belongs to this step: under the same costs, and on the same data. */
export function luckAt(view: StudyView, wide: boolean): Pictured | null {
  if (view.step === 4) return view.fresh;
  if (view.step < 2) return view.free;
  return view.step === 2 && !wide ? view.single : view.many;
}

/** The kind of a rule and its settings, in words. */
export function nameFor(rule: Rule, unit: "" | ".bar", { t, num, dec }: Words): string {
  if (rule.family === "coin-flips") return t("race.winner", { n: num(rule.coin + 1) });
  const [a, b] = settings(rule);
  const kind = t(`build.${rule.family}`);
  const length = (value: number) => t(`build.days${unit}`, { n: num(value) });
  if (rule.family === "crossings") return t("judged.name2", { kind, a: length(a), b: length(b) });
  if (rule.family === "band-reversal")
    return t("judged.name2", {
      kind,
      a: length(a),
      b: t("build.deviations", { n: dec(b, 1) }),
    });
  return t("judged.name", { kind, a: length(a) });
}

/** Names both rules if the verdict is about another one than the visitor has chosen. */
export function otherText(view: StudyView, words: Words): string | null {
  if (!view.other) return null;
  const unit = unitOf(view.checked?.market ?? null);
  return words.t("judged.other", {
    name: nameFor(view.run.rule, unit, words),
    mine: nameFor(view.asked, unit, words),
  });
}

/** Why the engine counts another number of tries than there are settings in the picture of luck. */
export function countText(view: StudyView, seen: number, { t, num }: Words): string | null {
  const { trials, many, free } = view;
  const settings = (many ?? free)?.settings;
  if (trials === null || settings === undefined || trials === settings) return null;
  const c = num(trials);
  if (trials > seen) return t("count.before", { c });
  return trials > settings ? t("count.peek", { c, s: num(settings) }) : t("count.same", { c });
}

/** The return that stands on the axis of the pile at this step. */
export function valueAt(view: StudyView): number {
  const { step, run, checked, opened } = view;
  if (step === 0 || checked === null) return total(run.gross);
  if (step === 1) return total(checked.known);
  if (step === 4 && opened?.fresh != null) return total(opened.fresh);
  return total(checked.paid);
}

interface CurveProps {
  readonly view: StudyView;
  readonly market: MarketInfo | null;
  /** Milliseconds of one change. */
  readonly time: number;
  readonly busy?: boolean;
}

export function RuleCurve({ view, market, time, busy = false }: CurveProps) {
  const words = useWords();
  const still = useStill();
  const seen = useRef<Float64Array | null>(null);
  const from = useRef<Float64Array | null>(null);
  const { step, run, checked, opened, many, fresh } = view;
  const claimed = run.gross.capital;
  const now = step === 0 || checked === null ? claimed : step === 1 ? checked.known.capital : checked.paid.capital;
  const isOpen = step > 3 && opened?.fresh != null;

  const draw = useCallback(
    (stage: Stage, part: number, begins: boolean) => {
      if (begins) from.current = seen.current;
      const { t, pct, num } = words;
      const [old, later] = spans(market, words);
      const end = (now[now.length - 1] ?? 1) - 1;
      const first = total(run.gross);
      const lost = checked?.leak != null && (step === 1 || step === 2) ? checked.known.capital : null;
      const shape: CurveView = {
        now,
        claimed,
        later: checked === null ? [] : [checked.paid.capital],
        fresh: isOpen ? opened.fresh.capital : null,
        freshReturns: market?.finalReturns ?? NEW_RETURNS,
        band: step > 2 ? (many?.luck.band ?? null) : null,
        freshBand: isOpen ? (fresh?.luck.band ?? null) : null,
        lost,
        sayLost: step === 1,
        growing: step === 4,
      };
      seen.current = drawCurve(
        stage,
        shape,
        {
          old: t("chart.old", { span: old }),
          fresh: t("chart.new", { span: later }),
          freshShort: t("chart.newShort", { span: later }),
          closed: t("chart.closed"),
          band: t("chart.band"),
          now: pct(end),
          before: t("chart.before", { p: pct(first) }),
          end: isOpen ? pct(total(opened.fresh)) : "",
          gone: t("chart.gone", { n: num(Math.round(first * 100) - Math.round(end * 100)) }),
        },
        from.current,
        part,
      );
    },
    [words, market, now, claimed, run, checked, opened, many, fresh, step, isOpen],
  );

  const last = now[now.length - 1] ?? 1;
  const p = words.pct(last - 1);
  const label = isOpen
    ? words.t("chart.curveOpen", { p, q: words.pct(total(opened.fresh)) })
    : words.t("chart.curve", { p });
  return (
    <Chart
      draw={draw}
      label={label}
      change={`${String(step)} ${String(now.length)} ${String(last)}`}
      time={still ? 0 : time}
      className="curve"
      busy={busy}
    />
  );
}

interface PileProps {
  readonly luck: LuckResult | null;
  readonly value: number;
  readonly busy?: boolean;
}

export function Pile({ luck, value, busy = false }: PileProps) {
  const words = useWords();
  const list = luck?.best ?? NONE;
  const draw = useCallback(
    (stage: Stage) => {
      drawPile(stage, list, value, {
        rule: words.t("chart.thisRule", { p: words.pct(value) }),
        pct: (share) => words.pct(share),
        beyond: (count, end) => words.t("chart.beyond", { n: words.num(count), p: end }),
      });
    },
    [words, list, value],
  );
  const label = words.t("chart.pile", {
    n: words.num(list.length),
    k: words.num(above(list, value)),
    p: words.pct(value),
  });
  return <Chart draw={draw} label={label} className="pile" busy={busy} />;
}

const NONE = new Float64Array(0);
