import { useCallback, useRef } from "react";
import { Chart } from "../charts/Chart.tsx";
import { type CurveView, drawCurve } from "../charts/curve.ts";
import { drawPile } from "../charts/pile.ts";
import type { Stage } from "../charts/stage.ts";
import type { LuckResult, MarketInfo } from "../engine/api.ts";
import { useStill, useWords, type Words } from "../lab/context.tsx";
import { above, total } from "../lab/questions.ts";
import { NEW_RETURNS } from "../lab/scenes.ts";
import type { StudyView } from "../lab/useStudy.ts";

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

/** What luck reaches with as many tries as this step has counted. */
export function luckAt(view: StudyView, always: boolean): LuckResult | null {
  if (view.step === 4) return view.fresh;
  return view.step < 3 && !always ? view.single : view.many;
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
}

export function RuleCurve({ view, market, time }: CurveProps) {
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
        band: step > 2 ? (many?.band ?? null) : null,
        freshBand: isOpen ? (fresh?.band ?? null) : null,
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
  const label =
    isOpen
      ? words.t("chart.curveOpen", { p, q: words.pct(total(opened.fresh)) })
      : words.t("chart.curve", { p });
  return <Chart draw={draw} label={label} change={`${String(step)} ${String(now.length)} ${String(last)}`} time={still ? 0 : time} className="curve" />;
}

interface PileProps {
  readonly luck: LuckResult | null;
  readonly value: number;
  readonly extent?: readonly [number, number];
}

export function Pile({ luck, value, extent }: PileProps) {
  const words = useWords();
  const list = luck?.best ?? NONE;
  const low = extent?.[0];
  const high = extent?.[1];
  const draw = useCallback(
    (stage: Stage) => {
      const text = { rule: words.t("chart.thisRule", { p: words.pct(value) }), pct: (share: number) => words.pct(share) };
      if (low === undefined || high === undefined) drawPile(stage, list, value, text);
      else drawPile(stage, list, value, text, [low, high]);
    },
    [words, list, value, low, high],
  );
  const label = words.t("chart.pile", {
    n: words.num(list.length),
    k: words.num(above(list, value)),
    p: words.pct(value),
  });
  return <Chart draw={draw} label={label} className="pile" />;
}

const NONE = new Float64Array(0);
