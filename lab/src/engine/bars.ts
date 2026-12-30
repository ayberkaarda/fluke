/** Prices of one instrument, as far as the rules of the lab read them. */

export interface Bars {
  /** Milliseconds since 1970. */
  readonly time: Float64Array;
  readonly close: Float64Array;
  /** NaN where the source gives none. Only the look-ahead check reads it, to choose its places. */
  readonly volume: Float64Array;
}

export function part(bars: Bars, from: number, to: number): Bars {
  return {
    time: bars.time.slice(from, to),
    close: bars.close.slice(from, to),
    volume: bars.volume.slice(from, to),
  };
}

/** The relative change from each close to the next, one value less than there are bars. */
export function returnsOf(close: Float64Array): Float64Array {
  const returns = new Float64Array(close.length - 1);
  for (let t = 0; t < returns.length; t++) returns[t] = close[t + 1]! / close[t]! - 1;
  return returns;
}

/** One text for each return that is not 0, made of its time and its size, to find out whether two
 * series share bars. */
export function marksOf(bars: Bars): Set<string> {
  const marks = new Set<string>();
  const returns = returnsOf(bars.close);
  for (let t = 0; t < returns.length; t++)
    if (returns[t] !== 0) marks.add(`${String(bars.time[t + 1])} ${String(Math.round(returns[t]! * 1e9))}`);
  return marks;
}
