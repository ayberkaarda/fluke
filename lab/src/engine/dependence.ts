/** How far returns depend on the ones before them. A port of `fluke.honesty.dependence`. */
import { GROUPS } from "./engine.ts";
import { type Floats, centred, sum } from "./sums.ts";

const FEWEST_GROUPS = 8;

/** The sums of neighbouring returns. */
export function groupSums(returns: Floats, groups = GROUPS): Float64Array {
  const bars = returns.length;
  const sums = new Float64Array(GROUPS);
  for (let g = 0; g < GROUPS; g++) {
    const from = Math.floor((g * bars) / GROUPS);
    const to = Math.floor(((g + 1) * bars) / GROUPS);
    sums[g] = returns[from]! + sum(returns, from + 1, to);
  }
  return joined(sums, groups);
}

/** Fewer and longer groups. Their number has to be a part of the one there is. */
export function joined(sums: Floats, groups: number): Float64Array {
  const size = sums.length / groups;
  return Float64Array.from({ length: groups }, (_, g) => sum(sums, g * size, (g + 1) * size));
}

/** The best length of the blocks of a bootstrap. Politis and White (2004), equation 14. */
export function blockLength(returns: Float64Array): number {
  const bars = returns.length;
  const moved = centred(returns);
  const row = Math.max(5, Math.ceil(Math.sqrt(Math.log10(bars))));
  const most = Math.min(Math.ceil(Math.sqrt(bars)) + row, bars - row - 1);
  // Python takes all lags from a Fourier transform. Only the first ones are ever used.
  const covariance = (lag: number): number => {
    let total = 0;
    for (let t = lag; t < bars; t++) total += moved[t]! * moved[t - lag]!;
    return total / bars;
  };
  const known = Float64Array.from({ length: Math.min(most + row, bars) }, (_, lag) => covariance(lag));
  const longest = Math.ceil(Math.min(3 * Math.sqrt(bars), bars / 3));
  if (!(known[0]! > 0)) return 1;
  const limit = 2 * Math.sqrt(Math.log10(bars) / bars);
  // The last lag that matters: after it, `row` correlations in a row are close to 0.
  let lag = 0;
  let quiet = 0;
  for (let k = 1; k < known.length && quiet < row; k++) {
    if (Math.abs(known[k]! / known[0]!) < limit) quiet++;
    else {
      quiet = 0;
      lag = k;
    }
  }
  if (quiet < row) lag = most;
  const window = Math.min(2 * Math.max(lag, 1), most);
  let spectrum = 0;
  let slope = 0;
  for (let k = 1; k <= window; k++) {
    const weighted = Math.min(1, 2 * (1 - k / window)) * known[k]!;
    spectrum += weighted;
    slope += k * weighted;
  }
  spectrum = known[0]! + 2 * spectrum;
  slope *= 2;
  if (!(spectrum > 0)) return longest;
  const best = (((1.5 * slope * slope) / (spectrum * spectrum)) * bars) ** (1 / 3);
  return Math.min(Math.max(best, 1), longest);
}

/** Into how many groups these returns are cut: 64, 32, 16 or 8. */
export function groupCount(returns: Float64Array): number {
  const bars = returns.length;
  const length = Math.max(2 * blockLength(returns), Math.cbrt(bars));
  let groups = GROUPS;
  while (groups > FEWEST_GROUPS && bars / groups < 0.875 * length) groups /= 2;
  return groups;
}
