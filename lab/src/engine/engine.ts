/**
 * The engine, a port of `fluke.engine`. It turns signals into positions and measures them.
 *
 * `measured` is the only way in for a result. The signal of bar t is held while the price goes from
 * close t to close t + 1, and there is no option for anything else.
 */
import type { Costs, Metrics } from "./api.ts";
import { must } from "./errors.ts";

export const GROUPS = 64;
const VOLATILITY_BARS = 20;
/** A result that varies less than this is taken as steady, and has no Sharpe ratio. */
export const STEADY = 1e-14;
/** If a bar leaves no more than this part of the capital, all of it counts as lost. Next to nothing
 * the rounding of a return would decide whether something is left. */
export const RUIN = 1e-6;

export const FREE: Costs = { fee: 0, spread: 0, slippage: 0 };

export function isFree(costs: Costs): boolean {
  return costs.fee === 0 && costs.spread === 0 && costs.slippage === 0;
}

export function checkCosts({ fee, spread, slippage }: Costs): void {
  must(fee >= 0 && fee <= 0.5, "The fee is not from 0 to 0.5");
  must(spread >= 0 && spread <= 0.5, "The spread is not from 0 to 0.5");
  must(slippage >= 0 && slippage <= 10, "The slippage is not from 0 to 10");
}

/** The cost of trading at the close of each bar, computed from this bar and earlier ones. */
export function ratesOf(costs: Costs, close: Float64Array): Float64Array {
  const fixed = costs.fee + costs.spread / 2;
  const rates = new Float64Array(close.length).fill(fixed);
  if (costs.slippage === 0) return rates;
  for (let t = 1; t < close.length; t++) {
    const first = Math.max(1, t - VOLATILITY_BARS + 1);
    let total = 0;
    for (let i = first; i <= t; i++) {
      const move = close[i]! / close[i - 1]! - 1;
      total += move * move;
    }
    rates[t] = fixed + costs.slippage * Math.sqrt(total / (t - first + 1));
  }
  return rates;
}

export interface Measured {
  readonly metrics: Metrics;
  /** What was earned in each bar after costs. */
  readonly net: Float64Array;
  /** The sums of neighbouring returns, and the deviation of all, as the ledger keeps them. */
  readonly row: Float64Array;
}

/** Before `from` a rule trades as anywhere else, but nothing of it is counted. So it brings along the
 * position that it holds, and its ruin. */
export function measured(
  signals: Float64Array, returns: Float64Array, rates: Float64Array, barsPerYear: number, from = 0,
): Measured {
  const bars = returns.length - from;
  const net = new Float64Array(bars);
  const row = new Float64Array(GROUPS + 1);
  let growth = 0;
  let mean = 0;
  let squares = 0;
  // Logarithm of the capital divided by its peak so far, and the lowest such value.
  let level = 0;
  let deepest = 0;
  let turnover = 0;
  let exposure = 0;
  let paid = 0;
  let position = from > 0 ? signals[from - 1]! : 0;
  let ruined = isRuined(signals, returns, rates, from);
  let group = 0;
  let end = Math.floor(bars / GROUPS);
  let part = 0;
  for (let t = 0; t < bars; t++) {
    while (t === end) {
      row[group] = part;
      group++;
      part = 0;
      end = Math.floor(((group + 1) * bars) / GROUPS);
    }
    const wanted = signals[from + t]!;
    let earned = 0;
    if (!ruined) {
      const change = Math.abs(wanted - position);
      const cost = change * rates[from + t]!;
      position = wanted;
      turnover += change;
      exposure += Math.abs(position);
      paid += cost;
      earned = position * returns[from + t]! - cost;
      if (earned <= RUIN - 1) {
        earned = -1;
        ruined = true;
      }
      const step = Math.log1p(earned);
      growth += step;
      level = Math.min(level + step, 0);
      deepest = Math.min(deepest, level);
    }
    net[t] = earned;
    part += earned;
    const away = earned - mean;
    mean += away / (t + 1);
    squares += away * (earned - mean);
  }
  row[GROUPS - 1] = part;
  // Of one bar alone the spread is unknown, and there is no Sharpe ratio.
  const deviation = bars > 1 ? Math.sqrt(squares / (bars - 1)) : NaN;
  const varies = deviation > STEADY * (1 + Math.abs(mean));
  row[GROUPS] = varies ? deviation : 0;
  const year = Math.sqrt(barsPerYear);
  const metrics = {
    totalReturn: Math.expm1(growth),
    annualReturn: Math.expm1((growth / bars) * barsPerYear),
    annualVolatility: deviation * year,
    sharpe: varies ? (mean / deviation) * year : NaN,
    maxDrawdown: 0 - Math.expm1(deepest),
    annualTurnover: (turnover / bars) * barsPerYear,
    exposure: exposure / bars,
    costs: paid,
    ruined,
  };
  return { metrics, net, row };
}

/** Capital after each return, beginning with 1. */
export function capitalOf(net: Float64Array): Float64Array {
  const capital = new Float64Array(net.length + 1);
  capital[0] = 1;
  for (let t = 0; t < net.length; t++) capital[t + 1] = capital[t]! * (1 + net[t]!);
  return capital;
}

/** Whether a rule has lost everything before bar `end`. */
function isRuined(signals: Float64Array, returns: Float64Array, rates: Float64Array, end: number): boolean {
  let position = 0;
  for (let t = 0; t < end; t++) {
    const wanted = signals[t]!;
    if (wanted * returns[t]! - Math.abs(wanted - position) * rates[t]! <= RUIN - 1) return true;
    position = wanted;
  }
  return false;
}

/** The capital at the end, beginning with 1 at the bar `from`, and nothing else. For thousands of
 * runs of which only this is needed. */
export function finalCapital(
  signals: Float64Array, returns: Float64Array, rates: Float64Array, from: number,
): number {
  if (isRuined(signals, returns, rates, from)) return 1;
  let capital = 1;
  let position = from > 0 ? signals[from - 1]! : 0;
  for (let t = from; t < returns.length; t++) {
    const wanted = signals[t]!;
    const net = wanted * returns[t]! - Math.abs(wanted - position) * rates[t]!;
    if (net <= RUIN - 1) return 0;
    position = wanted;
    capital *= 1 + net;
  }
  return capital;
}
