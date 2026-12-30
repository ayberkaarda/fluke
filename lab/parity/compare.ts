/** Compares answers of the browser engine with the golden ones, number by number. */

/** Numbers that go through log, exp, a power or an angle differ in their last digits between
 * platforms. This is how far they may be apart, as a part of the expected value. */
export const TOLERANCE = 1e-11;
/** Below this size a difference counts as such, and not as a part of the value. */
const SMALLEST = 1e-3;

export interface Outcome {
  /** Values that have to be the same to the last bit. */
  readonly exact: number;
  /** Values that may differ within the tolerance, and how many of them are the same anyway. */
  readonly near: number;
  readonly nearButSame: number;
  /** The largest difference among them. */
  readonly farthest: number;
  /** What differs too much: the place, what Python says, and what was found. */
  readonly wrong: readonly string[];
  readonly wrongs: number;
}

export class Comparison {
  #exact = 0;
  #near = 0;
  #same = 0;
  #farthest = 0;
  #wrongs = 0;
  readonly #wrong: string[] = [];

  /** Every bit has to agree. */
  exact(place: string, expected: unknown, found: unknown): void {
    this.#walk(place, expected, found, (a, b) => {
      this.#exact++;
      return a === b;
    });
  }

  near(place: string, expected: unknown, found: unknown): void {
    this.#walk(place, expected, found, (a, b) => {
      if (typeof a !== "number" || typeof b !== "number") {
        this.#exact++;
        return a === b;
      }
      this.#near++;
      if (a === b) this.#same++;
      const apart = Math.abs(a - b) / Math.max(Math.abs(a), SMALLEST);
      if (!(apart <= TOLERANCE)) return false;
      this.#farthest = Math.max(this.#farthest, apart);
      return true;
    });
  }

  #walk(place: string, expected: unknown, found: unknown, agree: (a: unknown, b: unknown) => boolean): void {
    const a = simple(expected);
    const b = simple(found);
    if (Array.isArray(a) && Array.isArray(b)) {
      if (a.length === b.length) a.forEach((one, i) => { this.#walk(`${place}[${String(i)}]`, one, b[i], agree); });
      else this.#fail(`${place}.length`, a.length, b.length);
    } else if (isObject(a) && isObject(b)) {
      // The golden answers name what is compared. The browser may say more.
      for (const [name, one] of Object.entries(a)) this.#walk(`${place}.${name}`, one, b[name], agree);
    } else if (!agree(a, b)) this.#fail(place, a, b);
  }

  #fail(place: string, expected: unknown, found: unknown): void {
    this.#wrongs++;
    if (this.#wrong.length < 20) this.#wrong.push(`${place}: ${JSON.stringify(expected)}, found ${JSON.stringify(found)}`);
  }

  get outcome(): Outcome {
    return {
      exact: this.#exact, near: this.#near, nearButSame: this.#same, farthest: this.#farthest,
      wrong: this.#wrong, wrongs: this.#wrongs,
    };
  }
}

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** As it would come out of a JSON file, which has no NaN. */
function simple(value: unknown): unknown {
  if (ArrayBuffer.isView(value)) return Array.from(value as unknown as ArrayLike<number>);
  if (value === undefined || (typeof value === "number" && !Number.isFinite(value))) return null;
  return value;
}
