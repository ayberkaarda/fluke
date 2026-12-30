/** How certain a Sharpe ratio is, and what the best of many shows by luck. A port of
 * `fluke.honesty.sharpe`. Everything is per bar and not per year. */
import { groupCount, groupSums } from "./dependence.ts";
import { normal, normalQuantile, student, studentQuantile } from "./distributions.ts";
import { GROUPS, STEADY } from "./engine.ts";
import { type Floats, centred, deviation, mean, squared, sum } from "./sums.ts";

const EULER_GAMMA = 0.5772156649015329;
const FEWEST_GROUPS = 8;

export interface Record {
  readonly sharpe: number;
  readonly bars: number;
  readonly skew: number;
  readonly kurtosis: number;
  /** Into how many groups the returns were cut; 0 if there were too few. */
  readonly groups: number;
  readonly groupError: number;
}

/** NaN for returns that do not vary. */
export function sharpeRatio(returns: Floats): number {
  const spread = deviation(returns);
  return spread > STEADY ? mean(returns) / spread : NaN;
}

export function recordOf(returns: Float64Array): Record {
  const spread = deviation(returns);
  const moved = centred(returns);
  const squares = squared(moved);
  const size = mean(squares);
  const sharpe = mean(returns) / spread;
  let groups = 0;
  let groupError = 0;
  if (returns.length >= GROUPS) {
    // What each return adds to the ratio, to the first order: Lo (2002), appendix A.
    const root = Math.sqrt(size);
    const parts = moved.map((x) => x / root - (sharpe / 2) * ((x / root) * (x / root) - 1));
    groups = Math.max(FEWEST_GROUPS, Math.min(groupCount(returns), groupCount(parts)));
    groupError = (deviation(groupSums(parts, groups)) * Math.sqrt(groups)) / returns.length;
  }
  return {
    sharpe,
    bars: returns.length,
    skew: mean(moved.map((x, t) => x * squares[t]!)) / size ** 1.5,
    kurtosis: mean(squared(squares)) / (size * size),
    groups,
    groupError,
  };
}

/** Standard error of the ratio, if no return depends on the ones before it. */
function plainError({ sharpe, skew, kurtosis, bars }: Record): number {
  const shape = 1 - skew * sharpe + ((kurtosis - 1) / 4) * sharpe * sharpe;
  return Math.sqrt(Math.max(shape, 0) / (bars - 1));
}

/** How sure it is that the true ratio is above. The less certain of two answers counts. */
export function probabilityAbove(record: Record, threshold: number): number {
  const distance = record.sharpe - threshold;
  const error = plainError(record);
  const answers = [error ? normal(distance / error) : Number(distance > 0)];
  if (record.groups) {
    const ratio = record.groupError ? distance / record.groupError : distance < 0 ? -1e9 : 1e9;
    answers.push(student(ratio, record.groups - 1));
  }
  return distance > 0 ? Math.min(...answers) : Math.max(...answers);
}

/** How far the interval that holds this share of the cases goes to each side. */
export function reachOf(record: Record, share: number): number {
  const side = (1 + share) / 2;
  const plain = normalQuantile(side) * plainError(record);
  if (!record.groups) return plain;
  return Math.max(plain, studentQuantile(side, record.groups - 1) * record.groupError);
}

/** The best ratio to expect of independent trials without any skill. */
export function expectedMaximum(trials: number, spread: number): number {
  if (trials <= 1) return 0;
  const ordinary = normalQuantile(1 - 1 / trials);
  const extreme = normalQuantile(1 - 1 / (trials * Math.E));
  return Math.max(0, spread * ((1 - EULER_GAMMA) * ordinary + EULER_GAMMA * extreme));
}

/** Mean correlation of all pairs of rows. Each row has to vary. */
export function averageCorrelation(rows: readonly Floats[]): number {
  const count = rows.length;
  if (count < 2) return 0;
  const total = new Float64Array(rows[0]!.length);
  for (const row of rows) {
    const moved = centred(row);
    const size = Math.sqrt(sum(squared(moved)));
    for (let g = 0; g < total.length; g++) total[g]! += moved[g]! / size;
  }
  return (sum(squared(total)) - count) / (count * (count - 1));
}

/** How many independent trials the related ones are worth: between 1 and all of them. */
export function effectiveTrials(trials: number, correlation: number): number {
  return Math.min(trials, Math.max(1, correlation + (1 - correlation) * trials));
}
