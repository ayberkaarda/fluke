/** Reads the golden files. For Node.js only. */
import { readFileSync } from "node:fs";
import type { Golden } from "./golden.ts";

const NAMES = [
  "random", "distributions", "markets", "runs", "positions", "statistics", "leaks", "finals", "studies", "random-studies", "files",
] as const satisfies readonly (keyof Golden)[];

export function readGolden(): Golden {
  const files = NAMES.map((name) => [name, JSON.parse(readFileSync(`../golden/${name}.json`, "utf-8")) as unknown]);
  return Object.fromEntries(files) as Golden;
}
