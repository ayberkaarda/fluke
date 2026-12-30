/** Synthetic markets and null worlds, a port of `fluke.data.synthetic` and `fluke.data.nulls`. */
import { LIMITS, type PlantedSignal, type World } from "./api.ts";
import type { Bars } from "./bars.ts";
import { must, whole } from "./errors.ts";
import { Random } from "./random.ts";

const WARM_UP = 500;
const MAX_NOISE = 15;
const MAX_SHOCK = 0.75;
const MAX_CLUSTERED = 0.02;
const FIRST_PRICE = 100;
export const BARS_PER_YEAR = 252;
const GARCH = { shock: 0.08, memory: 0.9 };
const REGIMES = { ratio: 3, calm: 200, stormy: 50 };
const FREEDOM = 4;
/** The variance of Student's t distribution with 4 degrees of freedom after the cut at 15. */
const CUT_VARIANCE = 1.9737223464072007;
const DAY = 86_400_000;
const MONDAY = Date.UTC(2000, 0, 3);

const WEATHERS = ["random-walk", "clusters", "heavy-tails", "regimes"];
const SIGNALS = ["momentum", "reversal", "hidden", "periods"];

function check(world: World): void {
  must(WEATHERS.includes(world.weather), "There is no such weather");
  must(whole(world.seed, 0, Number.MAX_SAFE_INTEGER), "The seed is not a whole number from 0");
  must(whole(world.searchReturns, 2, LIMITS.returns), "The old data are too short or too long");
  must(whole(world.finalReturns, 0, LIMITS.returns), "The new data are too long");
  must(world.searchReturns + world.finalReturns <= LIMITS.returns, "The market is too long");
  const volatility = world.volatility ?? 0.01;
  const most = world.weather === "clusters" ? MAX_CLUSTERED : 0.05;
  must(volatility > 0 && volatility <= most, `The volatility is not above 0 and at most ${String(most)}`);
  if (world.signal) {
    const { kind, bars, sharpe } = world.signal;
    must(SIGNALS.includes(kind), "There is no such signal");
    must(whole(bars, 1, kind === "hidden" ? 1 : WARM_UP), "The bars of the signal are out of range");
    must(sharpe > 0 && sharpe <= 20, "The Sharpe ratio of the signal is not above 0 and at most 20");
  }
}

/** Make the bars of a world, old and new data together. */
export function makeBars(world: World): Bars {
  check(world);
  const { close, shapes } = closesOf(world);
  const n = close.length;
  for (let i = 0; i < 2 * n; i++) shapes.normal(); // High and low, which no rule here reads.
  const volume = new Float64Array(n);
  for (let t = 0; t < n; t++) volume[t] = Math.exp(shapes.normal() * 0.5 + 10);
  const time = new Float64Array(n);
  for (let t = 0; t < n; t++) time[t] = MONDAY + (Math.floor(t / 5) * 7 + (t % 5)) * DAY;
  return { time, close, volume };
}

/** The closes of a world, and the random numbers for everything else. */
export function closesOf(world: World, seeds: readonly number[] = [world.seed]): { close: Float64Array; shapes: Random } {
  const volatility = world.volatility ?? 0.01;
  const bars = world.searchReturns + world.finalReturns + 1;
  const n = bars + WARM_UP;
  // Every part has its own stream, so the noise stays the same when a signal is planted.
  const noise = new Random(seeds, 0);
  const states = new Random(seeds, 1);
  const shocks = new Float64Array(n);
  const heavy = world.weather === "heavy-tails";
  const divisor = Math.sqrt(CUT_VARIANCE);
  for (let t = 0; t < n; t++) {
    const z = heavy ? noise.student(FREEDOM) : noise.normal();
    const cut = Math.min(Math.max(z, -MAX_NOISE), MAX_NOISE);
    shocks[t] = heavy ? cut / divisor : cut;
  }
  const scale = scales(world, volatility, states, n);
  const signal = planted(world.signal, volatility, new Random(seeds, 2), n);
  const clusters = world.weather === "clusters";
  const all = walk(shocks, scale, signal, clusters ? GARCH.shock : 0, clusters ? GARCH.memory : 0);
  const close = all.slice(WARM_UP);
  const first = close[0]!;
  for (let t = 0; t < bars; t++) close[t] = (close[t]! / first) * FIRST_PRICE;
  return { close, shapes: new Random(seeds, 3) };
}

function scales(world: World, volatility: number, random: Random, n: number): Float64Array {
  const scale = new Float64Array(n).fill(volatility);
  if (world.weather !== "regimes") return scale;
  const { ratio, calm, stormy } = REGIMES;
  const share = stormy / (calm + stormy);
  const quiet = volatility / Math.sqrt(1 - share + share * ratio ** 2);
  let storm = random.uniform() < share;
  for (let t = 0; t < n; t++) {
    if (random.uniform() < (storm ? 1 / stormy : 1 / calm)) storm = !storm;
    scale[t] = storm ? quiet * ratio : quiet;
  }
  return scale;
}

interface Planted {
  readonly strength: number;
  readonly sign: number;
  /** 0 if the signal comes from the coin. */
  readonly lookback: number;
  readonly coin: Float64Array | null;
}

function planted(signal: PlantedSignal | undefined, volatility: number, coins: Random, n: number): Planted {
  if (!signal) return { strength: 0, sign: 1, lookback: 1, coin: null };
  const strength = (signal.sharpe / Math.sqrt(BARS_PER_YEAR)) * volatility;
  if (signal.kind === "momentum" || signal.kind === "reversal")
    return { strength, sign: signal.kind === "momentum" ? 1 : -1, lookback: signal.bars, coin: null };
  const throws = Float64Array.from({ length: Math.floor(n / signal.bars) + 1 }, () => coins.below(2) * 2 - 1);
  const coin = Float64Array.from({ length: n }, (_, t) => throws[Math.floor(t / signal.bars)]!);
  return { strength, sign: 1, lookback: 0, coin };
}

function walk(
  noise: Float64Array,
  scale: Float64Array,
  { strength, sign, lookback, coin }: Planted,
  shockWeight: number,
  memory: number,
): Float64Array {
  const n = noise.length;
  const close = new Float64Array(n);
  close[0] = 1;
  let signal = coin ? coin[0]! : 1;
  let relative = 1; // The variance of GARCH divided by its mean.
  for (let t = 1; t < n; t++) {
    const shock = Math.min(Math.max(noise[t]! * scale[t]! * Math.sqrt(relative), -MAX_SHOCK), MAX_SHOCK);
    if (shockWeight > 0 || memory > 0) {
      const last = shock / scale[t]!;
      relative = 1 - shockWeight - memory + shockWeight * (last * last) + memory * relative;
    }
    close[t] = close[t - 1]! * (1 + strength * signal + shock);
    if (coin) signal = coin[t]!;
    else signal = close[t]! >= close[Math.max(t - lookback, 0)]! ? sign : -sign;
  }
  return close;
}

/** The same returns in a random order, each exactly once, as `fluke.data.nulls.permuted`. */
export function permuted(close: Float64Array, ...seeds: number[]): Float64Array {
  const order = Int32Array.from({ length: close.length - 1 }, (_, i) => i + 1);
  new Random(seeds).shuffle(order);
  const other = new Float64Array(close.length);
  other[0] = close[0]!;
  let growth = 1;
  for (let t = 1; t < close.length; t++) {
    const from = order[t - 1]!;
    growth *= close[from]! / close[from - 1]!;
    other[t] = close[0]! * growth;
  }
  return other;
}
