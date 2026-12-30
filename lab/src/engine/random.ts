/**
 * The random numbers of NumPy: the same seed gives the same bits as `numpy.random.Generator` with
 * PCG64. O'Neill, PCG: A Family of Simple Fast Space-Efficient Statistically Good Algorithms for
 * Random Number Generation (2014); Marsaglia and Tsang, The Ziggurat Method for Generating Random
 * Variables (2000).
 */
import { STEPS, WIDTHS } from "./normal-tables.ts";

const TWO_32 = 4294967296;
const TWO_53 = 9007199254740992;

/** Where the tail of the normal distribution begins. */
const TAIL = 3.654152885361009;
/** The height of the density at the edge of each layer. */
const HEIGHTS = WIDTHS.map((width, i) => {
  const edge = width * 2 ** 52;
  return i === 0 ? 1 : Math.exp(-0.5 * edge * edge);
});

/** The upper 32 bits of a product of two numbers of 32 bits. */
function high(a: number, b: number): number {
  const a0 = a & 0xffff;
  const a1 = a >>> 16;
  const b0 = b & 0xffff;
  const b1 = b >>> 16;
  const middle = a1 * b0 + ((a0 * b0) >>> 16);
  const other = a0 * b1 + (middle & 0xffff);
  return a1 * b1 + Math.floor(middle / 65536) + Math.floor(other / 65536);
}

const low = (a: number, b: number): number => Math.imul(a, b) >>> 0;

/** The words of 32 bits of a whole number, the lowest first. */
function words(value: number): number[] {
  const found = [value >>> 0];
  if (value >= TWO_32) found.push(Math.floor(value / TWO_32));
  return found;
}

/** `numpy.random.SeedSequence(seeds, spawn_key=(child,)).generate_state(8)`. */
function seeded(seeds: readonly number[], child: number | null): Uint32Array {
  const entropy = seeds.flatMap(words);
  if (child !== null) {
    while (entropy.length < 4) entropy.push(0);
    entropy.push(...words(child));
  }
  let constant = 0x43b0d7e5;
  const hashed = (given: number): number => {
    let value = given ^ constant;
    constant = Math.imul(constant, 0x931e8875);
    value = Math.imul(value, constant);
    return value ^ (value >>> 16);
  };
  const mixed = (x: number, y: number): number => {
    const value = Math.imul(0xca01f9dd, x) - Math.imul(0x4973f715, y);
    return value ^ (value >>> 16);
  };
  const pool = new Int32Array(4);
  for (let i = 0; i < 4; i++) pool[i] = hashed(entropy[i] ?? 0);
  for (let from = 0; from < 4; from++)
    for (let to = 0; to < 4; to++) if (from !== to) pool[to] = mixed(pool[to]!, hashed(pool[from]!));
  for (let from = 4; from < entropy.length; from++)
    for (let to = 0; to < 4; to++) pool[to] = mixed(pool[to]!, hashed(entropy[from]!));

  const state = new Uint32Array(8);
  constant = 0x8b51f9dd;
  for (let i = 0; i < 8; i++) {
    let value = pool[i % 4]! ^ constant;
    constant = Math.imul(constant, 0x58f38ded);
    value = Math.imul(value, constant);
    state[i] = value ^ (value >>> 16);
  }
  return state;
}

export class Random {
  // The state and the increment, 128 bits each, the lowest word first.
  #s0 = 0;
  #s1 = 0;
  #s2 = 0;
  #s3 = 0;
  readonly #i0: number;
  readonly #i1: number;
  readonly #i2: number;
  readonly #i3: number;
  /** The last 64 bits. */
  #high = 0;
  #low = 0;
  /** Half of the bits of a draw, kept for the next question for 32 bits. */
  #kept: number | null = null;

  /** `default_rng(seeds)`, or its child of this number after `spawn`. */
  constructor(seeds: readonly number[], child: number | null = null) {
    const s = seeded(seeds, child);
    // The first word of 64 bits is the upper half of the state.
    this.#i0 = ((s[6]! << 1) | 1) >>> 0;
    this.#i1 = ((s[7]! << 1) | (s[6]! >>> 31)) >>> 0;
    this.#i2 = ((s[4]! << 1) | (s[7]! >>> 31)) >>> 0;
    this.#i3 = ((s[5]! << 1) | (s[4]! >>> 31)) >>> 0;
    this.#step();
    this.#add(s[2]!, s[3]!, s[0]!, s[1]!);
    this.#step();
  }

  #add(a0: number, a1: number, a2: number, a3: number): void {
    const c0 = this.#s0 + a0;
    const c1 = this.#s1 + a1 + Math.floor(c0 / TWO_32);
    const c2 = this.#s2 + a2 + Math.floor(c1 / TWO_32);
    const c3 = this.#s3 + a3 + Math.floor(c2 / TWO_32);
    this.#s0 = c0 >>> 0;
    this.#s1 = c1 >>> 0;
    this.#s2 = c2 >>> 0;
    this.#s3 = c3 >>> 0;
  }

  /** state = state * 0x2360ed051fc65da44385df649fccf645 + increment, modulo 2^128. */
  #step(): void {
    const a0 = this.#s0;
    const a1 = this.#s1;
    const a2 = this.#s2;
    const a3 = this.#s3;
    const m0 = 0x9fccf645;
    const m1 = 0x4385df64;
    const m2 = 0x1fc65da4;
    const m3 = 0x2360ed05;
    const c0 = low(a0, m0) + this.#i0;
    const c1 = high(a0, m0) + low(a0, m1) + low(a1, m0) + this.#i1 + Math.floor(c0 / TWO_32);
    const c2 =
      high(a0, m1) + high(a1, m0) + low(a0, m2) + low(a1, m1) + low(a2, m0) + this.#i2 +
      Math.floor(c1 / TWO_32);
    const c3 =
      high(a0, m2) + high(a1, m1) + high(a2, m0) + low(a0, m3) + low(a1, m2) + low(a2, m1) +
      low(a3, m0) + this.#i3 + Math.floor(c2 / TWO_32);
    this.#s0 = c0 >>> 0;
    this.#s1 = c1 >>> 0;
    this.#s2 = c2 >>> 0;
    // Below 2^53, so the remainder is exact.
    this.#s3 = c3 % TWO_32;
  }

  /** Draw 64 bits into `#high` and `#low`. */
  #draw(): void {
    this.#step();
    let h = this.#s3 ^ this.#s1;
    let l = this.#s2 ^ this.#s0;
    let turn = this.#s3 >>> 26;
    if (turn >= 32) {
      [h, l] = [l, h];
      turn -= 32;
    }
    if (turn === 0) {
      this.#high = h >>> 0;
      this.#low = l >>> 0;
    } else {
      this.#high = ((h >>> turn) | (l << (32 - turn))) >>> 0;
      this.#low = ((l >>> turn) | (h << (32 - turn))) >>> 0;
    }
  }

  /** From 0 to 1, without 1. */
  uniform(): number {
    this.#draw();
    return (this.#high * 2097152 + (this.#low >>> 11)) / TWO_53;
  }

  #bits32(): number {
    if (this.#kept !== null) {
      const kept = this.#kept;
      this.#kept = null;
      return kept;
    }
    this.#draw();
    this.#kept = this.#high;
    return this.#low;
  }

  /** A whole number from 0 up to, but without, `count`. At most 2^32 - 1 of them. */
  below(count: number): number {
    if (count === 1) return 0;
    for (;;) {
      const bits = this.#bits32();
      const rest = low(bits, count);
      // Lemire (2019): a few values are thrown away, so that all are equally likely.
      if (rest >= count || rest >= (TWO_32 - count) % count) return high(bits, count);
    }
  }

  /** Normal with mean 0 and variance 1. */
  normal(): number {
    for (;;) {
      this.#draw();
      const l = this.#low;
      const layer = l & 0xff;
      const part = (this.#high & 0x1fffffff) * 8388608 + (l >>> 9);
      const x = (l & 0x100) !== 0 ? -part * WIDTHS[layer]! : part * WIDTHS[layer]!;
      if (part < STEPS[layer]!) return x;
      if (layer === 0) {
        for (;;) {
          const beyond = -(1 / TAIL) * Math.log1p(-this.uniform());
          const height = -Math.log1p(-this.uniform());
          if (height + height > beyond * beyond)
            return (l & 0x20000) !== 0 ? -(TAIL + beyond) : TAIL + beyond;
        }
      }
      const step = HEIGHTS[layer - 1]! - HEIGHTS[layer]!;
      if (step * this.uniform() + HEIGHTS[layer]! < Math.exp(-0.5 * x * x)) return x;
    }
  }

  /** Gamma with a shape above 1. Marsaglia and Tsang, A Simple Method for Generating Gamma
   * Variables (2000). */
  gamma(shape: number): number {
    const b = shape - 1 / 3;
    const c = 1 / Math.sqrt(9 * b);
    for (;;) {
      let x: number;
      let v: number;
      do {
        x = this.normal();
        v = 1 + c * x;
      } while (v <= 0);
      v = v * v * v;
      const u = this.uniform();
      if (u < 1 - 0.0331 * (x * x) * (x * x)) return b * v;
      if (Math.log(u) < 0.5 * x * x + b * (1 - v + Math.log(v))) return b * v;
    }
  }

  /** Student's t with more than 2 degrees of freedom. */
  student(freedom: number): number {
    const top = this.normal();
    const bottom = this.gamma(freedom / 2);
    return (Math.sqrt(freedom / 2) * top) / Math.sqrt(bottom);
  }

  /** How many of `count` tries succeed. For a mean of at most 30, as everywhere here. */
  #binomial(count: number, chance: number): number {
    if (count === 0 || chance === 0) return 0;
    if (chance > 0.5) return count - this.#rare(count, 1 - chance);
    return this.#rare(count, chance);
  }

  #rare(count: number, chance: number): number {
    const other = 1 - chance;
    const none = Math.exp(count * Math.log1p(-chance));
    const mean = count * chance;
    const most = Math.min(count, Math.floor(mean + 10 * Math.sqrt(mean * other + 1)));
    let found = 0;
    let part = none;
    let u = this.uniform();
    while (u > part) {
      found++;
      if (found > most) {
        found = 0;
        part = none;
        u = this.uniform();
      } else {
        u -= part;
        part = ((count - found + 1) * chance * part) / (found * other);
      }
    }
    return found;
  }

  /** `count` balls into `count` boxes of the same size. */
  spread(count: number, boxes: Float64Array): void {
    const share = 1 / count;
    let rest = 1;
    let balls = count;
    boxes.fill(0);
    for (let i = 0; i < count - 1; i++) {
      const found = this.#binomial(balls, share / rest);
      boxes[i] = found;
      balls -= found;
      if (balls <= 0) return;
      rest -= share;
    }
    boxes[count - 1] = balls;
  }

  /** Put the values in a random order. */
  shuffle(values: Int32Array): void {
    for (let i = values.length - 1; i > 0; i--) {
      // NumPy does not use `below` here: it throws away what is too large behind a mask.
      const mask = 0xffffffff >>> Math.clz32(i);
      let j: number;
      do j = (this.#bits32() & mask) >>> 0;
      while (j > i);
      const kept = values[i]!;
      values[i] = values[j]!;
      values[j] = kept;
    }
  }
}
