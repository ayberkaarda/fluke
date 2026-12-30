/** Files of prices for the random questions, the same as `recipe` in studies/golden.py makes. */
import { Random } from "../src/engine/random.ts";

export interface Recipe {
  readonly kind: "ticks" | "still" | "jumps" | "turns" | "trend" | "flat" | "leap";
  readonly seed: number;
  readonly rows: number;
}

function next({ kind, rows }: Recipe, t: number, last: number, u: number, v: number): number {
  const move = (u - 0.5) * 0.03;
  switch (kind) {
    case "ticks":
      return last + Math.floor(u * 3 - 1) * 0.25;
    case "still":
      return v < 0.8 ? last : last * (1 + move);
    case "jumps":
      return last * (1 + move) * (v > 0.01 ? 1 : v < 0.005 ? 300 : 1 / 300);
    case "turns":
      return last * (t % 2 ? 1.01 : 0.99);
    case "trend":
      return last * (1.002 + move);
    case "flat":
      return t < rows * 0.7 ? 100 : 100 + (t % 7);
    case "leap": {
      const at = t / rows;
      if (at >= 0.575 && (t - 1) / rows < 0.575) return last * 3;
      return last * (at > 0.56 && at < 0.575 ? 0.99 : 1.006 + move);
    }
  }
}

export function fileOf(recipe: Recipe): string {
  const random = new Random([recipe.seed, recipe.rows]);
  let close = 100;
  let text = "date,close\n";
  for (let t = 0; t < recipe.rows; t++) {
    if (t > 0) {
      const u = random.uniform();
      close = Math.min(Math.max(next(recipe, t, close, u, random.uniform()), 1), 1e60);
    }
    text += `${new Date(Date.UTC(2001, 0, 1 + t)).toISOString().slice(0, 10)},${String(close)}\n`;
  }
  return text;
}
