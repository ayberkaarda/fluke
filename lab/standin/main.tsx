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
  return listen(standin(started === 1 ? how : {}));
}

/** The questions of the page, for the tests: `window.asked`. An opening has its own name. */
const asked: string[] = [];
Object.assign(window, { asked });
function listen(engine: Engine): Engine {
  return new Proxy(engine, {
    get(target, name: keyof Engine) {
      // A promise asks for `then`, which no engine has.
      if (!(name in target)) return undefined;
      const answer = target[name].bind(target) as (...all: unknown[]) => unknown;
      return (...all: unknown[]) => {
        const [first] = all;
        const opens = typeof first === "object" && first !== null && "openFinal" in first && first.openFinal === true;
        asked.push(opens ? "open" : name);
        return answer(...all);
      };
    },
  });
}

start(connect);
