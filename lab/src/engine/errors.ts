import type { ErrorCode } from "./api.ts";

/** Why a question to the engine has no answer. */
export class EngineError extends Error {
  readonly code: ErrorCode;

  constructor(code: ErrorCode, message: string) {
    super(message);
    this.name = "EngineError";
    this.code = code;
  }
}

/** Refuse a request that breaks a rule of api.ts. */
export function must(holds: boolean, message: string): asserts holds {
  if (!holds) throw new EngineError("bad-request", message);
}

/** Whether a value is a whole number in this range. */
export function whole(value: number, least: number, most: number): boolean {
  return Number.isSafeInteger(value) && value >= least && value <= most;
}
