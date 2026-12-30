/** Could the best of all variants have come out of variants that are worth nothing? A port of
 * `fluke.honesty.reality`, with the same resamples for the same seed. */
import { joined } from "./dependence.ts";
import type { Pulse } from "./pulse.ts";
import { Random } from "./random.ts";
import { type Floats, centred, deviation, mean } from "./sums.ts";

export const RESAMPLES = 2000;

export async function realityCheck(
  sums: readonly Floats[], chosen: number, groups: number, seed: number, pulse: Pulse,
): Promise<number> {
  const tables = sums.map((row) => joined(row, groups));
  const spreads = tables.map(deviation);
  const varies = tables.map((row, v) => {
    let most = 0;
    for (const x of row) most = Math.max(most, Math.abs(x));
    return spreads[v]! > 1e-9 * most;
  });
  if (!varies[chosen]) throw new Error("The returns of the chosen variant do not vary");
  const best = mean(tables[chosen]!) / spreads[chosen]!;

  // How often each group is in each resample, one row for each group.
  const random = new Random([seed]);
  const weights = Array.from({ length: groups }, () => new Float64Array(RESAMPLES));
  const boxes = new Float64Array(groups);
  for (let r = 0; r < RESAMPLES; r++) {
    random.spread(groups, boxes);
    for (let g = 0; g < groups; g++) weights[g]![r] = boxes[g]!;
  }
  const largest = new Float64Array(RESAMPLES).fill(-Infinity);
  const total = new Float64Array(RESAMPLES);
  const square = new Float64Array(RESAMPLES);
  for (const [v, table] of tables.entries()) {
    if (!varies[v]) continue;
    await pulse.beat("tests", v, tables.length);
    const row = centred(table);
    total.fill(0);
    square.fill(0);
    for (let g = 0; g < groups; g++) addGroup(total, square, weights[g]!, row[g]! / spreads[v]!);
    for (let r = 0; r < RESAMPLES; r++) {
      const middle = total[r]! / groups;
      const variance = (square[r]! - total[r]! * middle) / (groups - 1);
      // A resample of the same group again and again varies only by rounding.
      if (variance > 1e-9) {
        const reached = middle / Math.sqrt(variance);
        if (reached > largest[r]!) largest[r] = reached;
      } else if (middle > 1e-9) largest[r] = Infinity;
    }
  }
  let asGood = 0;
  for (const value of largest) if (value >= best) asGood++;
  // The sample itself counts as one of the resamples, so the value is never 0.
  return (1 + asGood) / (RESAMPLES + 1);
}

function addGroup(total: Float64Array, square: Float64Array, weights: Float64Array, value: number): void {
  for (let r = 0; r < total.length; r++) {
    const part = weights[r]! * value;
    total[r]! += part;
    square[r]! += part * value;
  }
}
