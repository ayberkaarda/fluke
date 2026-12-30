import type { RaceResult } from "../engine/api.ts";
import { range } from "./curve.ts";
import { ball, DAWN, INK, MARK, type Stage, SUN } from "./stage.ts";

/*
 * 1,000 rules in one frame. The lower canvas holds all rules, the upper one only the leader. As a
 * crowd, a dot is a stamp of one small picture. As paths, a frame adds only the new piece of every
 * line, as one path with one stroke, and nothing is cleared while time runs.
 */

export type RaceLook = "crowd" | "paths";

/** Where the parts of the picture stand. */
export interface Layout {
  readonly w: number;
  readonly h: number;
  readonly small: boolean;
  /** Distance of two dots. */
  readonly pitch: number;
  readonly left: number;
  readonly right: number;
  /** The upper edge of the dark line, and its height. */
  readonly line: number;
  readonly band: number;
  /** Returns at the ends of the axis. */
  readonly low: number;
  readonly high: number;
}

/** The smallest and the largest return of any rule at any time of a race. */
export function extent({ old, fresh }: RaceResult): readonly [number, number] {
  const [a, b] = [range(old.capital), range(fresh.capital)];
  return [Math.min(a[0], b[0]) - 1, Math.max(a[1], b[1]) - 1];
}

/** `ends` are the smallest and the largest return that have to find a place. */
export function layout(w: number, h: number, look: RaceLook, [least, most]: readonly [number, number]): Layout {
  const small = w < 1100;
  const side = small ? 16 : Math.max(56, (w - 1440) / 2 + 56);
  return {
    w,
    h,
    small,
    pitch: w < 700 ? 4.4 : small ? 7 : 10,
    left: side,
    right: w - side,
    line: small ? (look === "paths" ? h - 44 : h * 0.5 - 20) : 432,
    band: small ? 40 : 54,
    // On wide screens the axis leaves room for the words on the left. No return can be under -100 %.
    low: small || look === "paths" ? (least < -0.8 ? -1 : -0.8) : -1.7,
    high: Math.max(1.65, most * 1.02),
  };
}

/** The return of rule `rule` at a time that may lie between two bars. */
export function returnAt(race: RaceResult, rule: number, time: number): number {
  const old = time <= race.old.returns;
  const part = old ? race.old : race.fresh;
  const t = Math.max(0, Math.min(part.returns, old ? time : time - race.old.returns));
  const bar = Math.floor(t);
  const now = part.capital[bar * race.rules + rule] ?? 1;
  if (bar === t) return now - 1;
  return now + (t - bar) * ((part.capital[(bar + 1) * race.rules + rule] ?? now) - now) - 1;
}

export function leaderAt(race: RaceResult, time: number): number {
  if (time <= 0 || time >= race.old.returns) return race.winner;
  const at = Math.floor(time) * race.rules;
  let best = 0;
  for (let i = 1; i < race.rules; i++)
    if ((race.old.capital[at + i] ?? 0) > (race.old.capital[at + best] ?? 0)) best = i;
  return best;
}

/** In how many whole months of `month` returns a rule gained, up to a time in the old data. */
export function goodMonths(race: RaceResult, rule: number, time: number, month: number): readonly [number, number] {
  const months = Math.floor(Math.min(time, race.old.returns) / month + 1e-6);
  let good = 0;
  for (let m = 0; m < months; m++) {
    const from = race.old.capital[m * month * race.rules + rule] ?? 1;
    const to = race.old.capital[(m + 1) * month * race.rules + rule] ?? 1;
    if (to > from) good++;
  }
  return [good, months];
}

/** Where the leader stands, so that the page can put its name there. */
export interface Spot {
  readonly x: number;
  readonly y: number;
}

export class RacePainter {
  readonly #upper: Float32Array;
  readonly #lower: Float32Array;
  readonly #race: RaceResult;
  #drawn = 0;
  #jump = true;
  #stamp: HTMLCanvasElement | null = null;

  constructor(race: RaceResult) {
    this.#race = race;
    this.#upper = new Float32Array(race.rules * 2);
    this.#lower = new Float32Array(race.rules * 2);
  }

  /** The next picture is drawn anew: after a jump, another size or another look. */
  reset(): void {
    this.#drawn = 0;
    this.#jump = true;
  }

  draw(stage: Stage, place: Layout, look: RaceLook, time: number): Spot | null {
    const spot = look === "paths" ? this.#paths(stage, place, time) : this.#crowd(stage, place, time);
    this.#jump = false;
    return spot;
  }

  /** Dots walk to their new column, and take the next free place from the line outwards. */
  #heap(time: number, dots: Float32Array, room: number, place: Layout): void {
    const { left, right, pitch, low, high } = place;
    const columns = Math.floor((right - left) / pitch);
    const { rules } = this.#race;
    const column = new Int16Array(rules);
    const heights = new Int16Array(columns + 1);
    for (let i = 0; i < rules; i++) {
      const share = (returnAt(this.#race, i, time) - low) / (high - low);
      const at = Math.max(0, Math.min(columns, Math.round(share * columns)));
      column[i] = at;
      heights[at] = (heights[at] ?? 0) + 1;
    }
    const used = new Int16Array(columns + 1);
    for (let i = 0; i < rules; i++) {
      const at = column[i] ?? 0;
      const step = Math.min(pitch, room / (heights[at] ?? 1));
      const x = left + at * pitch;
      const y = (used[at] ?? 0) * step + pitch / 2 + 1;
      used[at] = (used[at] ?? 0) + 1;
      const [oldX, oldY] = [dots[2 * i] ?? 0, dots[2 * i + 1] ?? 0];
      dots[2 * i] = this.#jump ? x : oldX + (x - oldX) * 0.45;
      dots[2 * i + 1] = this.#jump ? y : oldY + (y - oldY) * 0.3;
    }
  }

  #dot(size: number): HTMLCanvasElement {
    if (this.#stamp?.width === size * 2) return this.#stamp;
    const stamp = document.createElement("canvas");
    stamp.width = stamp.height = size * 2;
    const x = stamp.getContext("2d");
    if (x !== null) {
      x.fillStyle = INK;
      x.beginPath();
      x.arc(size, size, size * 0.9, 0, 7);
      x.fill();
    }
    this.#stamp = stamp;
    return stamp;
  }

  #crowd({ layers: [low, top] }: Stage, place: Layout, time: number): Spot | null {
    if (low === undefined || top === undefined) return null;
    const race = this.#race;
    const { small, pitch, left, right, line, band, w, h } = place;
    const isNew = time > race.old.returns;
    ground(low, place);
    top.clearRect(0, 0, w, h);
    this.#heap(Math.min(time, race.old.returns), this.#upper, line - (small ? 96 : 60), place);
    if (isNew) this.#heap(time, this.#lower, h - line - band - 24, place);
    const stamp = this.#dot(Math.ceil(pitch));
    const r = pitch / 2;
    const under = line + band;
    const leader = leaderAt(race, time);
    for (let i = 0; i < race.rules; i++) {
      if (time > 0 && i === leader) continue;
      low.drawImage(stamp, (this.#upper[2 * i] ?? 0) - r, line - (this.#upper[2 * i + 1] ?? 0) - r, pitch, pitch);
      if (isNew)
        low.drawImage(stamp, (this.#lower[2 * i] ?? 0) - r, under + (this.#lower[2 * i + 1] ?? 0) - r, pitch, pitch);
    }
    low.fillStyle = "#fff";
    for (const tick of ticksOf(place)) low.fillRect(xOf(place, tick) - 1, line, 2, 6);
    if (time <= 0) return null;
    const ax = this.#upper[2 * leader] ?? 0;
    const ay = line - (this.#upper[2 * leader + 1] ?? 0);
    const size = small ? 7 : 11;
    if (isNew) {
      const bx = this.#lower[2 * leader] ?? 0;
      const by = under + (this.#lower[2 * leader + 1] ?? 0);
      const turn = under - (small ? 8 : 12);
      stroke(top, 8, 4, () => {
        top.moveTo(ax, ay);
        top.lineTo(ax, turn);
        top.lineTo(bx, turn);
        top.lineTo(bx, by);
      });
      ball(top, bx, by, size);
    }
    ball(top, ax, ay, size);
    return { x: Math.min(right, Math.max(left, ax)), y: ay };
  }

  #paths({ layers: [low, top] }: Stage, place: Layout, time: number): Spot | null {
    if (low === undefined || top === undefined) return null;
    const race = this.#race;
    const split = race.old.returns;
    const end = split + race.fresh.returns;
    const { small, line, w, h, right } = place;
    const left = pathLeft(place);
    const cut = pathCut(place);
    const X = (t: number) =>
      t <= split ? left + (t / split) * (cut - left) : cut + ((t - split) / race.fresh.returns) * (right - cut);
    const Y = (value: number) => line - 16 - ((value - place.low) / (place.high - place.low)) * (line - 60);
    if (this.#drawn === 0 || this.#drawn > time || this.#jump) {
      ground(low, place);
      low.fillStyle = DAWN;
      low.fillRect(cut, 0, w - cut, line);
      low.fillStyle = INK;
      low.fillRect(left, Y(0) - 1, right - left, 2);
      low.fillRect(cut - 1, 0, 2, line);
      this.#drawn = 0;
    }
    low.strokeStyle = "rgba(46, 15, 56, 0.16)";
    low.lineWidth = 1;
    for (let a = this.#drawn; a < time; ) {
      const b = Math.min(time, a < split ? split : end, a + 7);
      low.beginPath();
      for (let i = 0; i < race.rules; i++) {
        low.moveTo(X(a), Y(a === split ? 0 : returnAt(race, i, a)));
        low.lineTo(X(b), Y(returnAt(race, i, b)));
      }
      low.stroke();
      a = b;
    }
    this.#drawn = time;
    top.clearRect(0, 0, w, h);
    if (time <= 0) return null;
    const leader = leaderAt(race, time);
    const run = (from: number, to: number) => {
      stroke(top, 7, 3.5, () => {
        for (let t = from; t < to; t += 3) top.lineTo(X(t + 0.001), Y(t === from ? 0 : returnAt(race, leader, t)));
        top.lineTo(X(to), Y(returnAt(race, leader, to)));
      });
    };
    const now = Math.min(time, split);
    run(0, now);
    if (time > split) run(split, time);
    const value = returnAt(race, leader, now);
    ball(top, X(now), Y(value), small ? 7 : 10);
    if (time > split) ball(top, X(time), Y(returnAt(race, leader, time)), small ? 7 : 10);
    return { x: X(now), y: Y(value) };
  }
}

export const pathLeft = (place: Layout): number => (place.small ? 0 : place.left + 470);
export const pathCut = (place: Layout): number => pathLeft(place) + (place.right - pathLeft(place)) * 0.6;
export const xOf = (place: Layout, value: number): number =>
  place.left + ((value - place.low) / (place.high - place.low)) * (place.right - place.left);

export function ticksOf(place: Layout): readonly number[] {
  const step = place.high > 3.2 ? 1 : 0.5;
  const list = [-0.5, 0];
  for (let value = step; value < place.high; value += step) list.push(value);
  return list;
}

function ground(x: CanvasRenderingContext2D, { w, h, line, band }: Layout): void {
  x.clearRect(0, 0, w, h);
  x.fillStyle = SUN;
  x.fillRect(0, 0, w, line);
  x.fillStyle = INK;
  x.fillRect(0, line, w, band);
}

/** A magenta line on a white one, so that it can be told from the crowd. */
function stroke(x: CanvasRenderingContext2D, outer: number, inner: number, path: () => void): void {
  for (const [colour, width] of [
    ["#fff", outer],
    [MARK, inner],
  ] as const) {
    x.strokeStyle = colour;
    x.lineWidth = width;
    x.lineJoin = "round";
    x.beginPath();
    path();
    x.stroke();
  }
}
