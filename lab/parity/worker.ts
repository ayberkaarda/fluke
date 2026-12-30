import * as Comlink from "comlink";
import type { Bars } from "../src/engine/bars.ts";
import type { Golden } from "./golden.ts";
import { compareParts } from "./parts.ts";

/** Every price one bar too late. */
const late = (bars: Bars): Bars => {
  const close = bars.close.slice();
  close.copyWithin(1, 0);
  return { ...bars, close };
};

const work = {
  compare: (golden: Golden, shifted: boolean) => compareParts(golden, shifted ? late : undefined),
};
export type Work = typeof work;

Comlink.expose(work);
