/**
 * Sums that round like those of NumPy: values that lie next to each other are added in pairs of
 * groups and not one after the other.
 */
export type Floats = Float64Array | Float32Array;

export function sum(values: Floats, from = 0, to = values.length): number {
  const count = to - from;
  if (count < 8) {
    let total = 0;
    for (let i = from; i < to; i++) total += values[i]!;
    return total;
  }
  if (count > 128) {
    let half = Math.floor(count / 2);
    half -= half % 8;
    return sum(values, from, from + half) + sum(values, from + half, to);
  }
  let a = values[from]!;
  let b = values[from + 1]!;
  let c = values[from + 2]!;
  let d = values[from + 3]!;
  let e = values[from + 4]!;
  let f = values[from + 5]!;
  let g = values[from + 6]!;
  let h = values[from + 7]!;
  const even = to - (count % 8);
  for (let i = from + 8; i < even; i += 8) {
    a += values[i]!;
    b += values[i + 1]!;
    c += values[i + 2]!;
    d += values[i + 3]!;
    e += values[i + 4]!;
    f += values[i + 5]!;
    g += values[i + 6]!;
    h += values[i + 7]!;
  }
  let total = a + b + (c + d) + (e + f + (g + h));
  for (let i = even; i < to; i++) total += values[i]!;
  return total;
}

export function mean(values: Floats): number {
  return sum(values) / values.length;
}

export function squared(values: Floats): Float64Array {
  const squares = new Float64Array(values.length);
  for (let i = 0; i < values.length; i++) squares[i] = values[i]! * values[i]!;
  return squares;
}

export function centred(values: Floats): Float64Array {
  const middle = mean(values);
  const moved = new Float64Array(values.length);
  for (let i = 0; i < values.length; i++) moved[i] = values[i]! - middle;
  return moved;
}

/** Standard deviation with the divisor n - 1. */
export function deviation(values: Floats): number {
  return Math.sqrt(sum(squared(centred(values))) / (values.length - 1));
}

/** The place of the largest value that is a number, the first one if there are several, or -1. */
export function largest(values: ArrayLike<number>): number {
  let place = -1;
  for (let i = 0; i < values.length; i++)
    if (!Number.isNaN(values[i]) && (place < 0 || values[i]! > values[place]!)) place = i;
  return place;
}
