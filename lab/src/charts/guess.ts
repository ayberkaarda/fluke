import type { LuckResult } from "../engine/api.ts";
import { range } from "./curve.ts";
import { DAWN, INK, line, MARK, type Stage } from "./stage.ts";

export interface GuessView {
  readonly old: Float64Array;
  /** Null while the new data are closed. */
  readonly fresh: Float64Array | null;
  /** Markets without a signal, as thin lines behind the rule. Null before the guess. */
  readonly luck: LuckResult | null;
  readonly freshLuck: LuckResult | null;
}

export interface GuessWords {
  readonly old: string;
  readonly fresh: string;
  readonly freshShort: string;
  readonly closed: string;
  readonly lines: string;
  readonly oldEnd: string;
  readonly freshEnd: string;
}

export function drawGuess({ x, w, h, words }: Stage, view: GuessView, text: GuessWords): void {
  const { old, fresh, luck, freshLuck } = view;
  const small = w < 500;
  const cut = w * 0.62;
  const end = old[old.length - 1] ?? 1;
  const high = Math.max(2.5, range(old)[1] + 0.22, fresh === null ? 0 : range(fresh)[1] + 0.1);
  const low = Math.min(fresh === null ? 0.66 : 0.42, range(old)[0] - 0.05, fresh === null ? 1 : range(fresh)[0] - 0.05);
  const base = h - 24;
  const Y = (value: number) => 8 + ((high - value) / (high - low)) * (base - 8);
  const X = (i: number) => (i / (old.length - 1)) * cut;
  const Z = (i: number) => cut + (i / Math.max(1, (fresh?.length ?? 2) - 1)) * (w - cut - 2);

  x.clearRect(0, 0, w, h);
  x.fillStyle = DAWN;
  x.fillRect(cut, 0, w - cut, h);
  if (fresh !== null) {
    x.save();
    x.beginPath();
    x.rect(0, 0, w, base);
    x.clip();
    x.strokeStyle = small ? "rgba(46, 15, 56, 0.2)" : "rgba(46, 15, 56, 0.26)";
    x.lineWidth = 1;
    x.beginPath();
    for (const [result, place] of [
      [luck, X],
      [freshLuck, Z],
    ] as const) {
      if (result === null) continue;
      const { at } = result.band;
      for (let from = 0; from < result.paths.length; from += at.length) {
        x.moveTo(place(at[0] ?? 0), Y(result.paths[from] ?? 1));
        for (let i = 1; i < at.length; i++) x.lineTo(place(at[i] ?? 0), Y(result.paths[from + i] ?? 1));
      }
    }
    x.stroke();
    x.restore();
  }
  x.fillStyle = INK;
  x.fillRect(0, Y(1) - 1, fresh === null ? cut : w, 2);
  x.fillRect(cut - 1, 0, 2, h);
  const both = (curve: Float64Array, place: (i: number) => number) => {
    for (const [colour, width] of [
      ["#fff", small ? 6 : 8],
      [MARK, small ? 2.75 : 3.5],
    ] as const)
      line(x, curve.length, place, (i) => Y(curve[i] ?? 1), colour, width);
  };
  both(old, X);
  if (fresh !== null) both(fresh, Z);
  const tail = fresh === null ? 1 : Math.max(1, range(fresh, Math.floor(fresh.length * (small ? 0.52 : 0.74)))[1]);
  words([
    { x: 0, y: h - 17, text: text.old },
    { x: cut + 10, y: h - 17, text: small ? text.freshShort : text.fresh },
    fresh === null && {
      x: small ? cut + 10 : w - 10,
      anchor: small ? 0 : 1,
      y: small ? h - 36 : h - 17,
      text: text.closed,
    },
    text.oldEnd !== "" && { x: cut + 10, y: Math.max(0, Y(end) - 18), text: text.oldEnd, look: "mark big boxed" },
    fresh !== null && {
      x: w - 6,
      anchor: 1,
      y: Math.max(0, Y(tail) - (small ? 34 : 44)),
      text: text.freshEnd,
      look: "mark big boxed",
    },
    fresh !== null && { x: 0, y: 2, text: text.lines, look: small ? "folded boxed" : "boxed" },
  ]);
}
