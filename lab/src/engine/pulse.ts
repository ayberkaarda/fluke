/** Lets long work report how far it is, and be stopped. */
import type { Progress, Stage } from "./api.ts";
import { EngineError } from "./errors.ts";

/** Work without a break, in milliseconds. A worker hears a cancellation only between two parts. */
const PART = 60;

export class Pulse {
  readonly #tell: ((progress: Progress) => void) | null;
  #last = performance.now();
  #stopped = false;

  constructor(tell: ((progress: Progress) => void) | null = null) {
    this.#tell = tell;
  }

  stop(): void {
    this.#stopped = true;
  }

  tell(stage: Stage, done: number, total: number): void {
    this.#tell?.({ stage, done, total });
  }

  /** Call it often. If it is time for a break, `more` may add what is ready to the message. */
  async beat(stage: Stage, done: number, total: number, more?: () => Partial<Progress>): Promise<void> {
    if (performance.now() - this.#last < PART) return;
    this.#tell?.({ stage, done, total, ...more?.() });
    await new Promise((go) => setTimeout(go, 0));
    this.#last = performance.now();
    if (this.#stopped) throw new EngineError("cancelled", "The work was cancelled");
  }
}
