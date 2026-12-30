import type { Engine } from "../src/engine/api.ts";
import { start } from "../src/start.tsx";
import { type Behaviour, standin } from "./engine.ts";

/** The address can ask for a state, for example `standin.html?silent=run`. Only for tests. */
const query = new URLSearchParams(location.search);
const delay = query.get("delay");
const how: Behaviour = {
  ...(delay === null ? {} : { delay: Number(delay) }),
  ...pick("silent"),
  ...pick("broken"),
  ...pick("verdict"),
  ...pick("forecast"),
};

function pick<K extends keyof Behaviour>(name: K): Partial<Record<K, Behaviour[K]>> {
  const value = query.get(name);
  return value === null ? {} : ({ [name]: value as Behaviour[K] } as Partial<Record<K, Behaviour[K]>>);
}

let started = 0;
/** After "Calculate again" the stand-in behaves, so that the way out of the error can be tested. */
function connect(): Engine {
  started += 1;
  return standin(started === 1 ? how : {});
}

start(connect);
