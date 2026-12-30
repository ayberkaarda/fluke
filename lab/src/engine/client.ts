/** Starts the engine in a worker. This is what the page imports, together with the types of api.ts. */
import * as Comlink from "comlink";
import { type Engine, LIMITS, type Options } from "./api.ts";
import { EngineError } from "./errors.ts";
import type { Answer, Ask, Desk, Given } from "./worker.ts";

export { EngineError } from "./errors.ts";

export function connect(): Engine {
  const worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module", name: "engine" });
  const desk = Comlink.wrap<Desk>(worker);
  const open = new Set<(error: EngineError) => void>();
  let closed: EngineError | null = null;
  let last = 0;
  const end = (error: EngineError): void => {
    closed ??= error;
    worker.terminate();
    for (const reject of open) reject(closed);
    open.clear();
  };
  worker.addEventListener("error", () => {
    end(new EngineError("failed", "The engine could not be started or has failed"));
  });

  const ask = <Name extends Ask>(
    name: Name, given: Given<Name>, { onProgress, signal }: Options = {},
  ): Promise<Answer<Name>> => {
    const id = ++last;
    return new Promise((resolve, reject) => {
      const cancelled = (): void => {
        done();
        void desk.stop(id);
        reject(new EngineError("cancelled", "The work was cancelled"));
      };
      const done = (): void => {
        open.delete(reject);
        signal?.removeEventListener("abort", cancelled);
      };
      if (closed) {
        reject(closed);
        return;
      }
      if (signal?.aborted) {
        reject(new EngineError("cancelled", "The work was cancelled"));
        return;
      }
      open.add(reject);
      signal?.addEventListener("abort", cancelled);
      const tell = onProgress
        ? Comlink.proxy((progress: Parameters<typeof onProgress>[0]) => {
            if (open.has(reject)) onProgress(progress);
          })
        : null;
      // The types of Comlink do not follow a generic method.
      const call = desk.ask as unknown as Desk["ask"];
      call(id, name, given, tell).then(
        (reply) => {
          done();
          if (reply.ok) resolve(reply.value);
          else reject(new EngineError(reply.code, reply.message));
        },
        (error: unknown) => {
          done();
          reject(new EngineError("failed", String(error)));
        },
      );
    });
  };

  void desk.open(new URL("data/forecast.json", document.baseURI).href);
  return {
    openStudy: () => ask("openStudy", []),
    count: (study, market) => ask("count", [study, market]),
    makeMarket: (world, options) => ask("makeMarket", [world], options),
    truth: (market) => ask("truth", [market]),
    readCsv: async (file, name, options) => {
      if (file.size > LIMITS.csvBytes)
        return { kind: "refused", problems: [{ line: null, code: "file-too-large", number: LIMITS.csvBytes }], more: 0 };
      const content = await file.arrayBuffer().catch((error: unknown) => {
        throw new EngineError("failed", `The file cannot be read: ${String(error)}`);
      });
      return ask("readCsv", [new Uint8Array(content), name], options);
    },
    run: (request, options) => ask("run", [request], options),
    race: (request, options) => ask("race", [request], options),
    luck: (request, options) => ask("luck", [request], options),
    lookAhead: (request, options) => ask("lookAhead", [request], options),
    audit: (request, options) => ask("audit", [request], options),
    forecast: () => ask("forecast", []),
    forget: (market) => ask("forget", [market]),
    close: () => {
      end(new EngineError("closed", "The engine was closed"));
    },
  };
}
