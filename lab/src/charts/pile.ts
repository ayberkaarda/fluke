import { ball, INK, MARK, type Stage } from "./stage.ts";

/*
 * One dot is one market without a signal. Full dots did better than the rule, open dots did not.
 * If a column is too high, only the vertical distance shrinks.
 */

export interface Scale {
  readonly low: number;
  readonly high: number;
  /** Distance of two dots in pixels. */
  readonly pitch: number;
  readonly X: (value: number) => number;
}

export function scaleOf(w: number, low: number, high: number): Scale {
  const pitch = w < 500 ? 4.4 : w < 700 ? 5.4 : 6.6;
  const wide = Math.floor(w / pitch) * pitch;
  return { low, high, pitch, X: (value) => ((value - low) / (high - low)) * wide };
}

/** A round end of the axis: at least +200 %, more if a rule or the luck is far out. */
export function reach(values: ArrayLike<number>, value: number): readonly [number, number] {
  const sorted = Float64Array.from(values).sort();
  const most = Math.max(sorted[Math.floor(sorted.length * 0.99)] ?? 0, value * 1.06, 2);
  const steps = [2, 3, 5, 10, 20, 50, 100, 1000];
  return [(sorted[0] ?? 0) < -0.8 || value < -0.8 ? -1 : -0.8, steps.find((step) => most <= step) ?? most];
}

export interface Dots {
  readonly x: Float64Array;
  readonly y: Float64Array;
  /** Markets that lie beyond the right end. They get no dot, because it would stand at a wrong place. */
  readonly beyond: number;
  /** The market that each dot stands for, so that the columns fill up from all sides at once. */
  readonly of: Uint32Array;
}

export function place(values: ArrayLike<number>, w: number, scale: Scale, room: number): Dots {
  const columns = Math.floor(w / scale.pitch);
  const heights = new Int32Array(columns + 1);
  const all = values.length;
  const of = Uint32Array.from({ length: all }, (_, i) => (all % 7919 === 0 ? i : (i * 7919) % all)).filter(
    (market) => (values[market] ?? 0) <= scale.high,
  );
  const size = of.length;
  const x = new Float64Array(size);
  const y = new Float64Array(size);
  for (let i = 0; i < size; i++) {
    const value = values[of[i] ?? 0] ?? 0;
    const at = Math.round(((value - scale.low) / (scale.high - scale.low)) * columns);
    const column = Math.max(0, Math.min(columns, at));
    x[i] = column * scale.pitch;
    y[i] = heights[column] ?? 0;
    heights[column] = (heights[column] ?? 0) + 1;
  }
  const up = Math.min(scale.pitch, room / Math.max(1, ...heights));
  return { x, y: y.map((value) => value * up), of, beyond: all - size };
}

/** Ticks that fit into the width, always with 0. */
export function ticks(scale: Scale, w: number): readonly number[] {
  const room = w < 500 ? 58 : 76;
  const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find((wide) => scale.X(scale.low + wide) >= room) ?? 1000;
  const list = [];
  for (let value = scale.low < -0.5 ? -0.5 : 0; value < scale.high - step * 0.1; value += value < 0 ? 0.5 : step)
    list.push(value);
  return list;
}

export interface PileWords {
  readonly rule: string;
  readonly pct: (share: number) => string;
  /** Says how many markets lie beyond the end of the axis. */
  readonly beyond: (count: number, end: string) => string;
}

/** `value` is the rule in question, or null as long as there is none. */
export function drawPile(
  { x, w, h, words }: Stage,
  values: ArrayLike<number>,
  value: number | null,
  text: PileWords,
  [low, high]: readonly [number, number] = reach(values, value ?? 0),
): void {
  const small = w < 500;
  const scale = scaleOf(w, low, high);
  const base = h - 30;
  const r = scale.pitch * 0.42;
  const dots = place(values, w, scale, h - 74);
  x.clearRect(0, 0, w, h);
  x.fillStyle = INK;
  x.strokeStyle = INK;
  x.lineWidth = 1;
  for (const full of [false, true]) {
    x.beginPath();
    for (let i = 0; i < dots.x.length; i++) {
      if ((value === null || (values[dots.of[i] ?? 0] ?? 0) > value) !== full) continue;
      const a = dots.x[i] ?? 0;
      const b = base - 4 - r - (dots.y[i] ?? 0);
      const size = full ? r + 0.3 : r - 0.4;
      x.moveTo(a + size, b);
      x.arc(a, b, size, 0, 6.2832);
    }
    if (full) x.fill();
    else x.stroke();
  }
  const marks = ticks(scale, w);
  x.fillRect(0, base, w, 3);
  for (const tick of marks) x.fillRect(scale.X(tick) - 1, base, 2, 9);
  const at = value === null ? null : Math.max(12, Math.min(w - 12, scale.X(value)));
  if (at !== null) {
    x.fillStyle = MARK;
    x.fillRect(at - 1.5, 26, 3, base - 26);
    ball(x, at, base + 1, small ? 9 : 12);
  }
  // The words about the rest stand on top of the last columns, or at the left if the line of the rule
  // would run through them.
  const crossed = at !== null && at > w - 135;
  const top = dots.y.reduce((most, y, i) => ((dots.x[i] ?? 0) > w - 130 ? Math.max(most, y) : most), 0);
  words([
    dots.beyond > 0 && {
      x: crossed ? 0 : w,
      anchor: crossed ? 0 : 1,
      y: crossed ? 24 : Math.max(24, base - top - 34),
      text: text.beyond(dots.beyond, text.pct(high)),
    },
    at !== null && { x: at, anchor: 0.5, y: 4, text: text.rule, look: "mark" },
    ...marks
      .filter((tick) => at === null || Math.abs(scale.X(tick) - at) > (small ? 30 : 40))
      .map((tick) => ({ x: scale.X(tick), anchor: 0.5, y: h - 17, text: text.pct(tick) })),
  ]);
}
