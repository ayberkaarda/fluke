/** A page for the browser tests only. It is built like the site and never published. */
import * as Comlink from "comlink";
import { EngineError, connect } from "../src/engine/client.ts";
import type { Golden } from "./golden.ts";
import { compareStudies } from "./studies.ts";
import type { Work } from "./worker.ts";

const tools = {
  connect,
  isEngineError: (error: unknown): error is EngineError => error instanceof EngineError,
  parts: (golden: Golden, shifted = false) => {
    const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    return Comlink.wrap<Work>(worker).compare(golden, shifted);
  },
  studies: async (golden: Golden) => {
    const engine = connect();
    try {
      return await compareStudies(golden, engine);
    } finally {
      engine.close();
    }
  },
};
export type Tools = typeof tools;

declare global {
  interface Window {
    tools: Tools;
  }
}
window.tools = tools;
