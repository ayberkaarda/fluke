/** SHA-256 (FIPS 180-4), because the one of the browser answers only later and not at once. */

const PRIMES = (() => {
  const found: number[] = [];
  for (let n = 2; found.length < 64; n++) if (found.every((prime) => n % prime !== 0)) found.push(n);
  return found;
})();
// The cube roots need more digits than a number has, so they are corrected with whole numbers.
const root = (prime: number, power: bigint): number => {
  const wanted = BigInt(prime) << (32n * power);
  let guess = BigInt(Math.floor(prime ** (1 / Number(power)) * 4294967296));
  while (guess ** power > wanted) guess--;
  while ((guess + 1n) ** power <= wanted) guess++;
  return Number(guess & 0xffffffffn);
};
const ROUNDS = Int32Array.from(PRIMES, (prime) => root(prime, 3n));
const START = Int32Array.from(PRIMES.slice(0, 8), (prime) => root(prime, 2n));

export function sha256(message: Uint8Array): string {
  const bytes = new Uint8Array((Math.floor((message.length + 8) / 64) + 1) * 64);
  bytes.set(message);
  bytes[message.length] = 0x80;
  const view = new DataView(bytes.buffer);
  view.setUint32(bytes.length - 8, Math.floor(message.length / 536870912));
  view.setUint32(bytes.length - 4, (message.length * 8) >>> 0);
  const state = START.slice();
  const w = new Int32Array(64);
  for (let block = 0; block < bytes.length; block += 64) {
    for (let i = 0; i < 16; i++) w[i] = view.getInt32(block + 4 * i);
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15]!;
      const y = w[i - 2]!;
      const s0 = ((x >>> 7) | (x << 25)) ^ ((x >>> 18) | (x << 14)) ^ (x >>> 3);
      const s1 = ((y >>> 17) | (y << 15)) ^ ((y >>> 19) | (y << 13)) ^ (y >>> 10);
      w[i] = w[i - 16]! + s0 + w[i - 7]! + s1;
    }
    let a = state[0]!;
    let b = state[1]!;
    let c = state[2]!;
    let d = state[3]!;
    let e = state[4]!;
    let f = state[5]!;
    let g = state[6]!;
    let h = state[7]!;
    for (let i = 0; i < 64; i++) {
      const s1 = ((e >>> 6) | (e << 26)) ^ ((e >>> 11) | (e << 21)) ^ ((e >>> 25) | (e << 7));
      const one = (h + s1 + ((e & f) ^ (~e & g)) + ROUNDS[i]! + w[i]!) | 0;
      const s0 = ((a >>> 2) | (a << 30)) ^ ((a >>> 13) | (a << 19)) ^ ((a >>> 22) | (a << 10));
      const two = (s0 + ((a & b) ^ (a & c) ^ (b & c))) | 0;
      h = g;
      g = f;
      f = e;
      e = (d + one) | 0;
      d = c;
      c = b;
      b = a;
      a = (one + two) | 0;
    }
    state[0]! += a;
    state[1]! += b;
    state[2]! += c;
    state[3]! += d;
    state[4]! += e;
    state[5]! += f;
    state[6]! += g;
    state[7]! += h;
  }
  return Array.from(state, (word) => (word >>> 0).toString(16).padStart(8, "0")).join("");
}

/** The checksum of signals in the ledger of Python. The last one is never held and does not count. */
export function signalKey(signals: Float64Array): string {
  const held = signals.slice(0, -1);
  // Adding 0 turns -0 into 0, which is the same position.
  for (let t = 0; t < held.length; t++) held[t]! += 0;
  return sha256(new Uint8Array(held.buffer));
}
