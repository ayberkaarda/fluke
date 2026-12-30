/** How often the best rule of one half of the time falls behind in the other half. A port of
 * `fluke.honesty.overfitting`. */
import type { Pulse } from "./pulse.ts";
import { squared, sum } from "./sums.ts";

export const BLOCKS = 16;
export const MIN_VARIANTS = 10;

/** Every choice of half of the blocks, in the order of `itertools.combinations`. */
function choices(blocks: number): Uint8Array[] {
  const found: Uint8Array[] = [];
  const chosen = new Uint8Array(blocks);
  const choose = (from: number, missing: number): void => {
    if (missing === 0) found.push(chosen.slice());
    for (let block = from; missing > 0 && block <= blocks - missing; block++) {
      chosen[block] = 1;
      choose(block + 1, missing - 1);
      chosen[block] = 0;
    }
  };
  choose(0, blocks / 2);
  return found;
}

export async function overfittingProbability(
  returns: readonly Float64Array[], pulse: Pulse, blocks = BLOCKS,
): Promise<number> {
  const variants = returns.length;
  const length = Math.floor(returns[0]!.length / blocks);
  const start = returns[0]!.length - length * blocks;
  const sums = Array.from({ length: blocks }, () => new Float64Array(variants));
  const squares = Array.from({ length: blocks }, () => new Float64Array(variants));
  returns.forEach((row, v) => {
    const all = squared(row);
    for (let b = 0; b < blocks; b++) {
      sums[b]![v] = sum(row, start + b * length, start + (b + 1) * length);
      squares[b]![v] = sum(all, start + b * length, start + (b + 1) * length);
    }
  });
  const bars = (length * blocks) / 2;
  const inside = new Float64Array(variants);
  const outside = new Float64Array(variants);
  const all = choices(blocks);
  const behind = new Float64Array(all.length);
  for (const [c, chosen] of all.entries()) {
    if (c % 64 === 0) await pulse.beat("tests", c, all.length);
    ratios(sums, squares, chosen, 1, bars, inside);
    ratios(sums, squares, chosen, 0, bars, outside);
    behind[c] = lateShare(inside, outside);
  }
  return sum(behind) / behind.length;
}

/** The Sharpe ratio of each variant in one half, or 0 for a variant that did nothing. */
function ratios(
  sums: readonly Float64Array[], squares: readonly Float64Array[], chosen: Uint8Array, side: number,
  bars: number, into: Float64Array,
): void {
  const variants = into.length;
  const total = into;
  const square = new Float64Array(variants);
  total.fill(0);
  for (let b = 0; b < chosen.length; b++) {
    if (chosen[b] !== side) continue;
    const from = sums[b]!;
    const from2 = squares[b]!;
    for (let v = 0; v < variants; v++) {
      total[v]! += from[v]!;
      square[v]! += from2[v]!;
    }
  }
  for (let v = 0; v < variants; v++) {
    const t = total[v]!;
    const s = square[v]!;
    const variance = (s - (t * t) / bars) / (bars - 1);
    into[v] = variance <= (1e-12 * s) / bars || s === 0 ? 0 : t / bars / Math.sqrt(variance);
  }
}

/** The share of the best variants inside that are not above the median outside. */
function lateShare(inside: Float64Array, outside: Float64Array): number {
  const variants = inside.length;
  let highest = -Infinity;
  for (let v = 0; v < variants; v++) if (inside[v]! > highest) highest = inside[v]!;
  let first = 0;
  let late = 0;
  let reached = NaN;
  let below = 0;
  let equal = 0;
  for (let v = 0; v < variants; v++) {
    if (inside[v] !== highest) continue;
    if (outside[v] !== reached) {
      reached = outside[v]!;
      below = 0;
      equal = 0;
      for (let other = 0; other < variants; other++) {
        if (outside[other]! < reached) below++;
        else if (outside[other] === reached) equal++;
      }
    }
    first++;
    if (below + (equal + 1) / 2 <= (variants + 1) / 2) late++;
  }
  return late / first;
}
