/** The rules of `fluke.strategies.rules`. A row of signals has one value for each bar. */
import { type HonestRule, LIMITS, type Rule } from "./api.ts";
import { must, whole } from "./errors.ts";
import { Random } from "./random.ts";

const TIE = 1e-12;

/** Signals of one rule for any closes. It sees nothing but them, and remembers only its coins. */
export type Signals = (close: Float64Array) => Float64Array;

/** A name that is the same for the same settings. */
export function ruleKey(rule: Rule): string {
  const peek = rule.peek === true ? " peek" : "";
  switch (rule.family) {
    case "crossings":
      return `crossings ${String(rule.short)} ${String(rule.long)}${peek}`;
    case "band-reversal":
      return `band-reversal ${String(rule.bars)} ${String(rule.width)}${peek}`;
    case "coin-flips":
      return `coin-flips ${String(rule.hold)} ${String(rule.seed)} ${String(rule.coin)}`;
    default:
      return `${rule.family} ${String(rule.bars)}${peek}`;
  }
}

export function isHonest(rule: Rule): rule is HonestRule {
  return rule.peek !== true;
}

export function honest(rule: Rule): HonestRule {
  return { ...rule, peek: false };
}

export function signalsOf(rule: Rule): Signals {
  const plain = plainSignals(rule);
  if (isHonest(rule)) return plain;
  must((rule as Rule).family !== "coin-flips", "A coin reads no prices, so it cannot peek");
  // The mistake: each bar gets the signal that is known one bar later. At the last bar there is no
  // next close yet, so the rule makes do with what there is.
  return (close) => {
    const row = plain(close);
    row.copyWithin(0, 1);
    return row;
  };
}

function plainSignals(rule: Rule): Signals {
  const bars = (value: number, least: number): number => {
    must(whole(value, least, LIMITS.lookback), `A number of bars is not from ${String(least)} to ${String(LIMITS.lookback)}`);
    return value;
  };
  switch (rule.family) {
    case "crossings": {
      const long = bars(rule.long, 2);
      const short = bars(rule.short, 1);
      must(short < long, "The short mean needs fewer bars than the long one");
      return (close) => crossing(close, short, long);
    }
    case "momentum": {
      const back = bars(rule.bars, 1);
      return (close) => momentum(close, back);
    }
    case "breakouts": {
      const window = bars(rule.bars, 1);
      return (close) => breakout(close, window);
    }
    case "band-reversal": {
      const window = bars(rule.bars, 2);
      const { width } = rule;
      must(width > 0 && width <= 100, "The width of a band is not above 0 and at most 100");
      return (close) => reversal(close, window, width);
    }
    case "coin-flips": {
      const hold = bars(rule.hold, 1);
      must(whole(rule.seed, 0, Number.MAX_SAFE_INTEGER), "The seed is not a whole number from 0");
      must(whole(rule.coin, 0, 0xffffffff), "The number of the coin is not a whole number from 0");
      return coin(hold, rule.seed, rule.coin);
    }
    default:
      must(false, "There is no such family of rules");
  }
}

function crossing(close: Float64Array, short: number, long: number): Float64Array {
  const row = new Float64Array(close.length);
  let quick = 0;
  let slow = 0;
  for (let t = 0; t < close.length; t++) {
    quick += close[t]! - (t >= short ? close[t - short]! : 0);
    slow += close[t]! - (t >= long ? close[t - long]! : 0);
    if (t >= long - 1)
      row[t] = quick / short - slow / long > TIE * Math.abs(slow / long) ? 1 : -1;
  }
  return row;
}

function momentum(close: Float64Array, back: number): Float64Array {
  const row = new Float64Array(close.length);
  for (let t = back; t < close.length; t++) row[t] = Math.sign(close[t]! - close[t - back]!);
  return row;
}

/** The largest and the smallest of the last closes are found by looking at each close twice at
 * most, whatever the window. */
function breakout(close: Float64Array, window: number): Float64Array {
  const n = close.length;
  const row = new Float64Array(n);
  // Places of closes that can still become the largest or the smallest one of a window.
  const high = new Int32Array(n);
  const low = new Int32Array(n);
  let highFrom = 0;
  let highTo = 0;
  let lowFrom = 0;
  let lowTo = 0;
  let position = 0;
  for (let t = 0; t < n; t++) {
    const now = close[t]!;
    if (t >= window) {
      if (high[highFrom]! < t - window) highFrom++;
      if (low[lowFrom]! < t - window) lowFrom++;
      if (now > close[high[highFrom]!]!) position = 1;
      else if (now < close[low[lowFrom]!]!) position = -1;
      row[t] = position;
    }
    while (highTo > highFrom && close[high[highTo - 1]!]! <= now) highTo--;
    while (lowTo > lowFrom && close[low[lowTo - 1]!]! >= now) lowTo--;
    high[highTo++] = t;
    low[lowTo++] = t;
  }
  return row;
}

/**
 * The band of Python needs two passes over the window at each bar. Here sums that are carried from
 * bar to bar decide wherever the answer is clear beyond their rounding error. Where it is not, the
 * bar is computed as in Python, so the signals are the same.
 */
function reversal(close: Float64Array, window: number, width: number): Float64Array {
  const n = close.length;
  const row = new Float64Array(n);
  let position = 0;
  let centre = 0;
  let first = 0;
  let second = 0;
  let farthest = 0;
  for (let t = window - 1; t < n; t++) {
    const now = close[t]!;
    if ((t - window + 1) % window === 0) {
      // Begin the sums again, so that rounding errors cannot pile up.
      centre = now;
      first = 0;
      second = 0;
      farthest = 0;
      for (let i = t - window + 1; i <= t; i++) {
        const x = close[i]! - centre;
        first += x;
        second += x * x;
        farthest = Math.max(farthest, Math.abs(x));
      }
    } else {
      const x = now - centre;
      const gone = close[t - window]! - centre;
      first += x - gone;
      second += x * x - gone * gone;
      farthest = Math.max(farthest, Math.abs(x));
    }
    const away = now - centre - first / window;
    const reach2 = (width * width * (second - (first * first) / window)) / (window - 1);
    const size = farthest + centre;
    const clear =
      Math.abs(away) > 1e-9 * size &&
      Math.abs(away * away - reach2) > 1e-9 * (1 + width * width) * size * size;
    if (clear) {
      if (away * away > reach2) position = away < 0 ? 1 : -1;
      else if (position * away >= 0) position = 0;
    } else position = plainReversal(close, t, window, width, position);
    row[t] = position;
  }
  return row;
}

/** One bar, computed in the order of the Python kernel. */
export function plainReversal(
  close: Float64Array, t: number, window: number, width: number, position: number,
): number {
  let total = 0;
  for (let i = t - window + 1; i <= t; i++) total += close[i]!;
  const mean = total / window;
  let squares = 0;
  for (let i = t - window + 1; i <= t; i++) {
    const x = close[i]! - mean;
    squares += x * x;
  }
  const reach = width * Math.sqrt(squares / (window - 1));
  let away = close[t]! - mean;
  if (Math.abs(away) <= TIE * mean) away = 0;
  if (away < -reach) return 1;
  if (away > reach) return -1;
  return position * away >= 0 ? 0 : position;
}

function coin(hold: number, seed: number, number: number): Signals {
  const random = new Random([seed, number]);
  const throws: number[] = [];
  return (close) => {
    const row = new Float64Array(close.length);
    while (throws.length * hold < close.length) throws.push(random.uniform() < 0.5 ? 1 : -1);
    for (let t = 0; t < row.length; t++) row[t] = throws[Math.floor(t / hold)]!;
    return row;
  };
}
