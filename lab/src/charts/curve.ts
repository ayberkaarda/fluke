import type { LuckBand } from "../engine/api.ts";
import { DAWN, INK, line, MARK, type Stage } from "./stage.ts";

/** All curves are capital that begins at 1, so 1.5 is a gain of 50 %. */
export interface CurveView {
  /** The rule as it stands after the corrections so far. */
  readonly now: Float64Array;
  /** What it showed at first. */
  readonly claimed: Float64Array;
  /** Curves that come later. They only set the scale, so that it does not jump between steps. */
  readonly later: readonly Float64Array[];
  /** In the new data, or null while they are closed. */
  readonly fresh: Float64Array | null;
  /** How many returns the new data have. */
  readonly freshReturns: number;
  readonly band: LuckBand | null;
  readonly freshBand: LuckBand | null;
  /** Hatch what was lost between the claimed curve and this one. */
  readonly lost: Float64Array | null;
  /** Say how many points were lost. */
  readonly sayLost: boolean;
  /** Whether the new curve grows from its beginning. */
  readonly growing: boolean;
}

export interface CurveWords {
  readonly old: string;
  readonly fresh: string;
  readonly freshShort: string;
  readonly closed: string;
  readonly band: string;
  readonly now: string;
  readonly before: string;
  readonly end: string;
  readonly gone: string;
}

const SPLIT = 0.62;
const last = (values: Float64Array): number => values[values.length - 1] ?? 1;

/** The largest and the smallest value. Curves can be too long for `Math.max(...values)`. */
export function range(values: ArrayLike<number>, from = 0): readonly [number, number] {
  let low = Infinity;
  let high = -Infinity;
  for (let i = from; i < values.length; i++) {
    const value = values[i] ?? 0;
    if (value < low) low = value;
    if (value > high) high = value;
  }
  return [low, high];
}

/** Places of a long series that are drawn. The last one is always among them, because the number
 * beside the curve is about it. */
export function thin(count: number, most: number): readonly number[] {
  const step = Math.max(1, Math.floor(count / most));
  const list = [];
  for (let i = 0; i < count - 1; i += step) list.push(i);
  list.push(count - 1);
  return list;
}

/** Draws the curve and returns what stands there now, as the start of the next change. */
export function drawCurve(
  stage: Stage,
  view: CurveView,
  words: CurveWords,
  from: Float64Array | null,
  part: number,
): Float64Array {
  const { x, w, h } = stage;
  const small = w < 500;
  const { fresh } = view;
  const isOpen = fresh !== null;
  const top = small ? 34 : 40;
  const base = h - 26;
  const claimedEnd = last(view.claimed);
  const nowEnd = last(view.now);

  let high = Math.max(1.4, range(view.claimed)[1], range(view.now)[1]);
  let low = Math.min(0.68, range(view.now)[0] - 0.03);
  for (const curve of [...view.later, ...(fresh === null ? [] : [fresh])]) {
    low = Math.min(low, range(curve)[0] - 0.03);
    if (curve === fresh) high = Math.max(high, range(curve)[1]);
  }
  if (view.band !== null) high = Math.max(high, last(view.band.high));
  high = 1 + (high - 1) * 1.04;

  const Y = (value: number) => top + ((high - value) / (high - low)) * (base - top);
  const cut = w * SPLIT;
  const count = view.now.length;
  const X = (i: number) => (i / (count - 1)) * cut;
  const Z = (i: number) => cut + (i / view.freshReturns) * (w - cut - 2);

  x.clearRect(0, 0, w, h);
  x.fillStyle = DAWN;
  x.fillRect(cut, 0, w - cut, h);

  const area = (band: LuckBand, place: (i: number) => number) => {
    x.beginPath();
    band.at.forEach((at, i) => {
      x.lineTo(place(at), Y(band.high[i] ?? 1));
    });
    for (let i = band.at.length - 1; i >= 0; i--) x.lineTo(place(band.at[i] ?? 0), Y(band.low[i] ?? 1));
    x.closePath();
    x.fillStyle = "rgba(255, 255, 255, 0.72)";
    x.fill();
    x.strokeStyle = INK;
    x.lineWidth = 1;
    x.setLineDash([1, 3]);
    x.stroke();
    x.setLineDash([]);
  };
  if (view.band !== null) area(view.band, X);
  if (isOpen && view.freshBand !== null) area(view.freshBand, Z);

  const lostPoints = view.lost === null ? 0 : claimedEnd - last(view.lost);
  if (view.lost !== null && lostPoints > 0.03) hatch(stage, view.claimed, view.lost, X, Y, cut);

  x.fillStyle = INK;
  x.fillRect(0, Y(1) - 1, isOpen ? w : cut, 2);
  x.fillRect(cut - 1, 0, 2, h);

  // More points than pixels cannot be seen, so long series are thinned out.
  const kept = thin(count, 1500);
  const points = kept.length;
  const at = (i: number) => kept[i] ?? 0;
  const half = thin(count, 750);
  if (view.now !== view.claimed && Math.abs(claimedEnd - nowEnd) > 0.01)
    line(
      x,
      half.length,
      (i) => X(half[i] ?? 0),
      (i) => Y(view.claimed[half[i] ?? 0] ?? 1),
      INK,
      1.5,
      [5, 4],
    );
  const old = from !== null && from.length === count ? from : view.now;
  const shown = part >= 1 ? view.now : view.now.map((value, i) => (old[i] ?? value) + (value - (old[i] ?? value)) * part);
  const thick = small ? 2.75 : 3.5;
  line(
    x,
    points,
    (i) => X(at(i)),
    (i) => Y(shown[at(i)] ?? 1),
    MARK,
    thick,
  );
  if (fresh !== null) {
    const length = Math.max(2, Math.round(fresh.length * (view.growing ? part : 1)));
    line(x, length, Z, (i) => Y(fresh[i] ?? 1), MARK, thick);
  }

  const inside = (y: number) => Math.max(0, Math.min(h - 30, y));
  let nowY = Math.min(h - 60, Y(nowEnd) - (small ? 13 : 16));
  if (fresh !== null) {
    // The value of the old data stands above the new curve if that one runs through it.
    const [tall, wide] = small ? [26, 72] : [32, 92];
    const near = fresh.subarray(0, Math.max(2, Math.ceil((wide / (w - cut)) * fresh.length)));
    const [lowest, highest] = range(near);
    if (Y(highest) < nowY + tall && Y(lowest) > nowY) nowY = Y(highest) - tall;
  }
  const beforeY = Math.min(Y(claimedEnd) - 10, nowY - 20);
  const tail = fresh === null ? 1 : Math.max(1, range(fresh, Math.floor(fresh.length * (small ? 0.35 : 0.74)))[1]);
  const endY = Math.max(0, Math.min(h - (small ? 42 : 48), Y(tail) - (small ? 26 : 36)));
  stage.words([
    { x: 0, y: h - 18, text: words.old },
    { x: cut + 10, y: h - 18, text: small ? words.freshShort : words.fresh },
    !isOpen && {
      x: small ? cut + 10 : w - 10,
      anchor: small ? 0 : 1,
      y: small ? h - 36 : h - 18,
      text: words.closed,
    },
    { x: cut + 10, y: inside(nowY), text: words.now, look: "mark big" },
    claimedEnd - nowEnd > 0.12 && { x: cut + 10, y: inside(beforeY), text: words.before },
    view.sayLost &&
      lostPoints > 0.12 && {
        x: cut - 14,
        anchor: 1,
        y: (Y(claimedEnd) + Y(nowEnd)) / 2 - 12,
        text: words.gone,
        look: "boxed",
      },
    view.band !== null && !isOpen && { x: 0, y: 4, text: words.band },
    isOpen && { x: w - 6, anchor: 1, y: endY, text: words.end, look: "mark big" },
  ]);
  return shown;
}

function hatch(
  { x, h }: Stage,
  upper: Float64Array,
  lower: Float64Array,
  X: (i: number) => number,
  Y: (value: number) => number,
  right: number,
): void {
  const step = Math.max(3, Math.floor(upper.length / 500));
  const end = upper.length - 1;
  x.save();
  x.beginPath();
  for (let i = 0; i <= end; i += step) x.lineTo(X(i), Y(upper[i] ?? 1));
  x.lineTo(X(end), Y(upper[end] ?? 1));
  x.lineTo(X(end), Y(lower[end] ?? 1));
  for (let i = end - (end % step); i >= 0; i -= step) x.lineTo(X(i), Y(lower[i] ?? 1));
  x.closePath();
  x.clip();
  x.strokeStyle = "rgba(46, 15, 56, 0.38)";
  x.lineWidth = 1.2;
  x.beginPath();
  for (let i = -h; i < right; i += 9) {
    x.moveTo(i, h);
    x.lineTo(i + h, 0);
  }
  x.stroke();
  x.restore();
}

/** The frame with its final size and without any result, for states that have none. */
export function drawFrame({ x, w, h, words }: Stage, text: { old: string; fresh: string; zero: string }): void {
  const cut = w * SPLIT;
  const y = h * 0.8;
  x.clearRect(0, 0, w, h);
  x.fillStyle = DAWN;
  x.fillRect(cut, 0, w - cut, h);
  x.fillStyle = INK;
  x.fillRect(0, y - 1, cut, 2);
  x.fillRect(cut - 1, 0, 2, h);
  words([
    { x: 0, y: h - 18, text: text.old },
    { x: cut + 10, y: h - 18, text: text.fresh },
    { x: cut - 8, anchor: 1, y: y - 24, text: text.zero },
  ]);
}
