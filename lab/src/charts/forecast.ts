import type { Coverage, ForecastData, ForecastPeriod } from "../engine/api.ts";
import { GOAL } from "../lab/cast.ts";
import { ball, DAWN, INK, MARK, type Stage, type Tag } from "./stage.ts";

type Range = ForecastPeriod["ranges"][number];

/** The range that the page talks about: the one that promises 90 of 100. */
export function mainRange(period: ForecastPeriod): Range {
  const range = period.ranges.reduce<Range | undefined>(
    (best, one) =>
      best === undefined || Math.abs(one.promised - 0.9) < Math.abs(best.promised - 0.9) ? one : best,
    undefined,
  );
  if (range === undefined) throw new Error("A period of the forecast has no range");
  return range;
}

export function isOutside(period: ForecastPeriod): boolean {
  const { low, high } = mainRange(period);
  return period.result < low || period.result > high;
}

/** Whether an opinion was right, or null without one. */
export function wasRight({ opinion, result }: ForecastPeriod): boolean | null {
  return opinion === "none" ? null : opinion === "up" === result > 0;
}

/** Which periods are shown together. If all of them would stand on top of each other, it is the part
 * around `now`. */
export function windowOf(count: number, now: number, w: number): readonly [number, number] {
  const small = w < 500;
  const room = w - (small ? 40 : 52) - 18;
  const size = Math.max(2, Math.min(count, Math.floor(room / (small ? 10 : 13)) + 1));
  const from = Math.min(count - size, Math.floor(now / size) * size);
  return [Math.max(0, from), Math.max(0, from) + size];
}

export interface WeeksWords {
  readonly pct: (share: number) => string;
  readonly which: string;
  readonly legendRange: string;
  readonly legendOpinion: string;
  /** Says which periods are shown, if not all are. */
  readonly part: (from: number, to: number) => string;
}

export function drawWeeks(
  { x, w, h, words }: Stage,
  data: ForecastData,
  chosen: number,
  text: WeeksWords,
): void {
  const small = w < 500;
  const [from, to] = windowOf(data.periods.length, chosen, w);
  const periods = data.periods.slice(from, to);
  const now = chosen - from;
  const left = small ? 40 : 52;
  const base = h - 78;
  const top = 30;
  const main = periods.map(mainRange);
  // The scale is that of all periods, so that it stays when another part is shown.
  const most = data.periods.reduce((largest, one) => {
    const { low, high } = mainRange(one);
    return Math.max(largest, high, -low, Math.abs(one.result));
  }, 0);
  const end = Math.ceil(most * 106) / 100;
  const X = (i: number) => left + 8 + (i / Math.max(1, periods.length - 1)) * (w - left - 18);
  const Y = (value: number) => top + ((end - value) / (2 * end)) * (base - top);
  x.clearRect(0, 0, w, h);
  x.fillStyle = DAWN;
  x.fillRect(left, 0, w - left, h);
  // The outer range first, so that the inner ones lie on it and get whiter.
  const shown = (periods[0]?.ranges ?? [])
    .map((range) => range.promised)
    .filter((promised) => promised <= (main[0]?.promised ?? 1))
    .sort((a, b) => b - a);
  shown.forEach((promised, layer) => {
    const of = (i: number) => periods[i]?.ranges.find((range) => range.promised === promised);
    x.beginPath();
    periods.forEach((_, i) => {
      x.lineTo(X(i), Y(of(i)?.high ?? 0));
    });
    for (let i = periods.length - 1; i >= 0; i--) x.lineTo(X(i), Y(of(i)?.low ?? 0));
    x.closePath();
    x.fillStyle = layer === shown.length - 1 ? "#fff" : "rgba(255, 255, 255, 0.57)";
    x.fill();
    x.strokeStyle = INK;
    x.lineWidth = layer === 0 ? 1.6 : 1;
    x.setLineDash(layer === 0 ? [] : [2, 3]);
    x.stroke();
    x.setLineDash([]);
  });
  x.fillStyle = INK;
  x.fillRect(left, Y(0) - 0.5, w - left, 1.5);
  x.fillRect(X(now) - 1, 28, 2, base - 22);
  x.fillRect(X(now) - 1, h - 54, 2, 24);
  const r = small ? 2.6 : 4;
  periods.forEach((period, i) => {
    const a = X(i);
    const b = Y(period.result);
    if (isOutside(period)) {
      x.fillStyle = "#fff";
      x.strokeStyle = MARK;
      x.lineWidth = 2.5;
      x.beginPath();
      x.rect(a - r - 1, b - r - 1, 2 * r + 2, 2 * r + 2);
      x.fill();
      x.stroke();
    } else {
      x.fillStyle = INK;
      x.beginPath();
      x.arc(a, b, r, 0, 7);
      x.fill();
    }
  });
  ball(x, X(now), Y(periods[now]?.result ?? 0), small ? 6 : 8);
  const row = h - 42;
  const s = small ? 3.4 : 5.4;
  periods.forEach((period, i) => {
    const a = X(i);
    if (period.opinion === "none") {
      x.fillStyle = INK;
      x.fillRect(a - s * 0.7, row - 1, s * 1.4, 2);
      return;
    }
    const d = period.opinion === "up" ? 1 : -1;
    x.beginPath();
    x.moveTo(a - s, row + d * s * 0.8);
    x.lineTo(a + s, row + d * s * 0.8);
    x.lineTo(a, row - d * s * 1.1);
    x.closePath();
    x.fillStyle = wasRight(period) === true ? INK : "#fff";
    x.strokeStyle = INK;
    x.lineWidth = small ? 1.3 : 1.8;
    x.fill();
    x.stroke();
  });
  const step = end > 0.09 ? 0.05 : end > 0.05 ? 0.04 : 0.02;
  words([
    ...[-step, 0, step].map((value) => ({ x: left - 6, anchor: 1, y: Y(value) - 9, text: text.pct(value) })),
    !small && { x: left + 8, y: 6, text: text.legendRange },
    { x: left + 8, y: h - 70, text: text.which },
    periods.length < data.periods.length && {
      x: w - 8,
      anchor: 1,
      y: small ? h - 22 : h - 70,
      text: text.part(data.first + from, data.first + to - 1),
    },
    !small && { x: left + 8, y: h - 22, text: text.legendOpinion },
  ]);
}

export interface KeptWords {
  readonly part: (share: number) => string;
  /** With one more digit, so that 87.6 does not look like 88. */
  readonly exact: (share: number) => string;
  readonly promised: string;
  /** For calm, usual, stormy and all weeks. */
  readonly names: readonly string[];
}

/** How much of the promise of 90 in 100 was kept. The yellow field is the goal, 88 to 92. */
export function drawKept({ x, w, h, words }: Stage, rows: readonly Coverage[], text: KeptWords): void {
  const wide = w > 480;
  const left = wide ? 150 : 96;
  const shares = rows.map((row) => row.kept / row.periods);
  const low = Math.min(0.8, Math.floor(Math.min(...shares) * 20 - 0.3) / 20);
  const X = (share: number) => left + ((share - low) / (1 - low)) * (w - left - 16);
  x.clearRect(0, 0, w, h);
  x.fillStyle = DAWN;
  x.fillRect(X(GOAL.low), 24, X(GOAL.high) - X(GOAL.low), h - 54);
  x.fillStyle = INK;
  x.fillRect(X(0.9) - 1, 24, 2, h - 54);
  x.fillRect(left, h - 30, w - left, 2);
  const tags: Tag[] = [];
  shares.forEach((share, i) => {
    const y = 50 + (i * (h - 96)) / Math.max(1, shares.length - 1);
    x.strokeStyle = INK;
    x.lineWidth = 2;
    x.beginPath();
    x.moveTo(X(0.9), y);
    x.lineTo(X(share), y);
    x.stroke();
    ball(x, X(share), y, 8);
    const name = text.names[i] ?? "";
    const isLess = share < 0.9;
    tags.push(
      {
        x: 0,
        y: y - (wide ? 9 : 17),
        text: wide ? name : name.replace(" ", "\n"),
      },
      {
        x: X(share) + (isLess ? -16 : 16),
        anchor: isLess ? 1 : 0,
        y: y - 9,
        text: text.exact(share),
      },
    );
  });
  const marks = [];
  for (let share = 1; share >= low - 0.001; share -= low < 0.7 ? 0.1 : 0.05) marks.push(share);
  words([
    ...tags,
    { x: X(0.9), anchor: 0.5, y: 2, text: text.promised },
    ...marks.map((share) => ({ x: X(share), anchor: 0.5, y: h - 20, text: text.part(share) })),
  ]);
}

export interface SilenceWords {
  readonly part: (share: number) => string;
  readonly title: string;
  readonly model: string;
  readonly coin: string;
}

/** How often the direction was right, by the share of the weeks that were answered. */
export function drawSilence({ x, w, h, words }: Stage, data: ForecastData, text: SilenceWords): void {
  const points = [...data.abstention].sort((a, b) => a.answered - b.answered);
  const all = data.alwaysUp.answered;
  const shares = points.map((point) => point.right / point.answered);
  const high = Math.max(0.62, Math.ceil(Math.max(...shares) * 20 + 0.4) / 20);
  const low = Math.min(0.48, Math.floor(Math.min(...shares) * 20 - 0.4) / 20);
  const X = (answered: number) => 44 + (answered / all) * (w - 64);
  const Y = (share: number) => 24 + ((high - share) / (high - low)) * (h - 58);
  x.clearRect(0, 0, w, h);
  x.fillStyle = INK;
  x.fillRect(44, h - 30, w - 44, 2);
  x.setLineDash([6, 5]);
  x.strokeStyle = INK;
  x.lineWidth = 1.5;
  x.beginPath();
  x.moveTo(44, Y(0.5));
  x.lineTo(w, Y(0.5));
  x.stroke();
  x.setLineDash([]);
  x.strokeStyle = MARK;
  x.lineWidth = 3;
  x.beginPath();
  points.forEach((point, i) => {
    x.lineTo(X(point.answered), Y(shares[i] ?? 0.5));
  });
  x.stroke();
  x.fillStyle = MARK;
  points.forEach((point, i) => {
    x.beginPath();
    x.arc(X(point.answered), Y(shares[i] ?? 0.5), 4.5, 0, 7);
    x.fill();
  });
  const marks: number[] = [];
  const step = high - low > 0.3 ? 0.1 : 0.05;
  for (let share = 0.5; share <= high; share += step) marks.push(share);
  for (let share = 0.5 - step; share > low; share -= step) marks.push(share);
  const second = Math.min(1, points.length - 1);
  words([
    ...marks.map((share) => ({ x: 38, anchor: 1, y: Y(share) - 9, text: text.part(share) })),
    ...[0.1, 0.5, 1].map((share) => ({ x: X(share * all), anchor: 0.5, y: h - 20, text: text.part(share) })),
    points.length > 0 && {
      x: X(points[second]?.answered ?? 0) + 6,
      y: Y(shares[second] ?? 0.5) - 34,
      text: text.model,
      look: "mark",
    },
    { x: w, anchor: 1, y: Y(0.5) + 5, text: text.coin },
    { x: 44, y: 0, text: text.title },
  ]);
}
