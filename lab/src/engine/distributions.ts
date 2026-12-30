/** The distributions behind the statistics, as in `fluke.honesty.dependence` and Python's
 * `statistics.NormalDist`. */

/** The part of the normal distribution above `x`, for x from 0 on. */
function tail(x: number): number {
  const density = Math.exp(-0.5 * x * x) / Math.sqrt(2 * Math.PI);
  if (x < 2.5) {
    // Abramowitz and Stegun, Handbook of Mathematical Functions, 26.2.11.
    let term = x;
    let total = x;
    for (let k = 3; term > total * 1e-17; k += 2) {
      term *= (x * x) / k;
      total += term;
    }
    return 0.5 - density * total;
  }
  // The continued fraction 26.2.14, from its end.
  let fraction = x;
  for (let k = 120; k > 0; k--) fraction = x + k / fraction;
  return density / fraction;
}

export function normal(x: number): number {
  return x < 0 ? tail(-x) : 1 - tail(x);
}

const polynomial = (r: number, ...factors: number[]): number =>
  factors.reduceRight((total, factor) => total * r + factor, 0);

/** The inverse of `normal`. Wichura, Algorithm AS 241, Applied Statistics 37(3), 1988. */
export function normalQuantile(probability: number): number {
  const q = probability - 0.5;
  if (Math.abs(q) <= 0.425) {
    const r = 0.180625 - q * q;
    return (
      (q *
        polynomial(
          r, 3.3871328727963665, 133.14166789178438, 1971.5909503065513,
          13731.69376550946, 45921.95393154987, 67265.7709270087,
          33430.57558358813, 2509.0809287301227,
        )) /
      polynomial(
        r, 1, 42.31333070160091, 687.1870074920579, 5394.196021424751,
        21213.794301586597, 39307.89580009271, 28729.085735721943,
        5226.495278852854,
      )
    );
  }
  const edge = Math.sqrt(-Math.log(q <= 0 ? probability : 1 - probability));
  const size =
    edge <= 5
      ? polynomial(
          edge - 1.6, 1.4234371107496835, 4.630337846156546, 5.769497221460691,
          3.6478483247632045, 1.2704582524523684, 0.2417807251774506,
          0.022723844989269184, 0.0007745450142783414,
        ) /
        polynomial(
          edge - 1.6, 1, 2.053191626637759, 1.6763848301838038, 0.6897673349851,
          0.14810397642748008, 0.015198666563616457, 0.0005475938084995345,
          1.0507500716444169e-9,
        )
      : polynomial(
          edge - 5, 6.657904643501103, 5.463784911164114, 1.7848265399172913,
          0.29656057182850487, 0.026532189526576124, 0.0012426609473880784,
          2.7115555687434876e-5, 2.0103343992922881e-7,
        ) /
        polynomial(
          edge - 5, 1, 0.599832206555888, 0.1369298809227358, 0.014875361290850615,
          0.0007868691311456133, 1.8463183175100548e-5, 1.421511758316446e-7,
          2.0442631033899397e-15,
        );
  return q < 0 ? -size : size;
}

/** The distribution of Student. Abramowitz and Stegun, 26.7.3 and 26.7.4. */
export function student(value: number, freedom: number): number {
  if (!Number.isFinite(value)) return value > 0 ? 1 : 0;
  const angle = Math.atan(value / Math.sqrt(freedom));
  const cosine = Math.cos(angle);
  const odd = freedom % 2 === 1;
  let term = odd ? cosine : 1;
  let total = freedom === 1 ? 0 : term;
  for (let k = odd ? 3 : 2; k < freedom - 1; k += 2) {
    term *= (cosine * cosine * (k - 1)) / k;
    total += term;
  }
  let inside = Math.sin(angle) * total;
  if (odd) inside = (2 / Math.PI) * (angle + inside);
  return (1 + inside) / 2;
}

/** The inverse of `student` for probabilities above one half, by halving. */
export function studentQuantile(probability: number, freedom: number): number {
  let low = 0;
  let high = 1e6;
  for (let i = 0; i < 100; i++) {
    const middle = (low + high) / 2;
    if (student(middle, freedom) < probability) low = middle;
    else high = middle;
  }
  return high;
}
