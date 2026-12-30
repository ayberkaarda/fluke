/** The entry of the worker. client.ts talks to it. */
import * as Comlink from "comlink";
import type { ErrorCode, Progress } from "./api.ts";
import { EngineError } from "./errors.ts";
import { Lab } from "./lab.ts";
import { Pulse } from "./pulse.ts";

type Asks = {
  [Name in keyof Lab]: Lab[Name] extends (...given: infer Given) => infer Answer
    ? { readonly given: Given extends [...infer Rest, Pulse] ? Rest : Given; readonly answer: Awaited<Answer> }
    : never;
};
export type Ask = keyof Asks;
export type Given<Name extends Ask> = Asks[Name]["given"];
export type Answer<Name extends Ask> = Asks[Name]["answer"];

export type Reply<T> =
  | { readonly ok: true; readonly value: T }
  | { readonly ok: false; readonly code: ErrorCode; readonly message: string };

/** The memory of all long rows of numbers, which moves to the page instead of being copied. */
function buffers(value: unknown, found = new Set<Transferable>()): Set<Transferable> {
  if (ArrayBuffer.isView(value)) found.add(value.buffer as ArrayBuffer);
  else if (typeof value === "object" && value !== null) for (const one of Object.values(value)) buffers(one, found);
  return found;
}

export class Desk {
  #lab = new Lab();
  readonly #running = new Map<number, Pulse>();

  open(forecast: string): void {
    this.#lab = new Lab(forecast);
  }

  async ask<Name extends Ask>(
    id: number, name: Name, given: Given<Name>, tell: ((progress: Progress) => void) | null,
  ): Promise<Reply<Answer<Name>>> {
    const pulse = new Pulse(tell);
    this.#running.set(id, pulse);
    try {
      const answer = this.#lab[name] as (...given: unknown[]) => unknown;
      const value = (await answer.call(this.#lab, ...given, pulse)) as Answer<Name>;
      return Comlink.transfer({ ok: true, value }, [...buffers(value)]);
    } catch (error) {
      const code = error instanceof EngineError ? error.code : "failed";
      return { ok: false, code, message: error instanceof Error ? error.message : String(error) };
    } finally {
      this.#running.delete(id);
    }
  }

  stop(id: number): void {
    this.#running.get(id)?.stop();
  }
}

Comlink.expose(new Desk());
