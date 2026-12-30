import { afterEach, expect, test, vi } from "vitest";
import type { AuditRequest, Engine, Judgement, Method, MethodName, Options } from "../engine/api.ts";
import { standin } from "../../standin/engine.ts";
import { addMany, checkNow, isChecked, openBench, pick, pickFamily, setPeek, slide, untried } from "./bench.ts";
import { formatFor } from "./format.ts";
import { Lab, LabError, watched } from "./lab.ts";
import { linesOf } from "./ownFile.ts";
import { signalsOf } from "../engine/rules.ts";
import {
  above,
  candidates,
  changes,
  check,
  dissent,
  held,
  isSplit,
  leakStory,
  middle,
  open,
} from "./questions.ts";
import { format, parse, whole } from "./route.ts";
import { ALL, crossings, distinct, honest, nameOf, peeking, start } from "./rules.ts";
import { BUILDER, LUCKY } from "./scenes.ts";

const place = { kind: "made", world: BUILDER } as const;
const fresh = () => openBench("test", place, start("crossings", false));

test("numbers follow the language, and a loss never depends on colour", () => {
  const [en, tr] = [formatFor("en"), formatFor("tr")];
  expect([en.pct(0.5), en.pct(-0.244), en.pct(-0.001), en.pct(12)]).toEqual(["+50%", "\u221224%", "0%", "+1,200%"]);
  expect([tr.pct(0.5), tr.pct(-0.244), tr.pct(0), tr.pct(12)]).toEqual(["+%50", "\u2212%24", "%0", "+%1.200"]);
  expect([en.dec(0.3071, 3), tr.dec(0.3071, 3), en.dec(-1.5, 1)]).toEqual(["0.307", "0,307", "\u22121.5"]);
  // The same size is rounded alike on both sides, and what is shown as zero has no sign.
  expect([en.pct(0.125), en.pct(-0.125), tr.pct(-0.125)]).toEqual(["+13%", "\u221213%", "\u2212%13"]);
  expect([en.dec(-0.0004, 3), tr.dec(-0.0004, 3), en.pct(-0.0004)]).toEqual(["0.000", "0,000", "0%"]);
  expect(en.moment(Date.UTC(2016, 0, 4, 9, 30))).toBe("4 January 2016, 09:30 UTC");
  expect(en.pct(Number.NaN)).toBe("\u2013");
  expect([en.date(Date.UTC(2016, 0, 4)), tr.date(Date.UTC(2016, 0, 4))]).toEqual(["4 January 2016", "4 Ocak 2016"]);
});

test("the address survives a round trip, and nonsense leads to the first screen", () => {
  expect(parse(format("race", { seed: "12" }))).toEqual({ place: "race", query: { seed: "12" } });
  expect(format("guess")).toBe("#guess");
  for (const hash of ["", "#", "#nothing", "#../x", "#constructor"]) expect(parse(hash).place).toBe("rule");
  expect(["3", "9", "-1", "1e1", "x", undefined].map((text) => whole(text, 0, 5, 2))).toEqual([3, 2, 2, 2, 2, 2]);
});

test("there are 224 settings, all different, and the first search takes 84 of them", () => {
  expect(new Set(ALL.map(nameOf)).size).toBe(224);
  expect(distinct(crossings(84))).toHaveLength(84);
  for (const rule of ALL) {
    expect(nameOf(peeking(rule))).toBe(`${nameOf(rule)}!`);
    expect(honest(peeking(rule))).toEqual(rule);
  }
});

test("every setting that was seen counts once and is never taken back", () => {
  let bench = fresh();
  expect(bench.tried).toHaveLength(1);
  bench = slide(bench, 0, 4);
  bench = slide(bench, 0, 3);
  expect(bench.tried).toHaveLength(2);
  bench = pickFamily(bench, "momentum");
  expect(bench.tried).toHaveLength(3);
  bench = setPeek(bench, true);
  expect(bench.tried).toHaveLength(4);
  // The check also shows the rule without the future. That one was seen before.
  bench = checkNow(bench, 1);
  expect(bench.tried).toHaveLength(4);
  bench = checkNow(setPeek(pickFamily(bench, "breakouts"), true), 1);
  expect(bench.tried.map(nameOf)).toContain("b15");
  expect(isChecked(bench)).toBe(true);
  expect(isChecked(pick(bench, start("band-reversal", true)))).toBe(false);
});

test("random tries never repeat and end when nothing is left", () => {
  let bench = fresh();
  for (let i = 0; i < 12; i++) bench = addMany(bench, untried(bench, 20));
  expect(bench.tried).toHaveLength(224);
  expect(untried(bench, 20)).toEqual([]);
});

test("positions and changes are read from a curve", () => {
  const closes = Float64Array.of(100, 110, 99, 99, 108.9);
  const capital = Float64Array.of(1, 1.1, 1.21, 1.21, 1.331);
  const path = { capital, metrics: { totalReturn: 0.331 } } as Parameters<typeof held>[0];
  expect([0, 1, 2, 3].map((bar) => Math.round(held(path, closes, bar)))).toEqual([1, -1, 0, 1]);
  // Nothing can be read from a day without a move, so it is no change.
  expect(changes(path, closes)).toBe(3);
});

test("the story of a leak is what the rule says when the prices end on that day", () => {
  const closes = Float64Array.from({ length: 400 }, (_, i) => 100 + 8 * Math.sin(i / 9) + 3 * Math.sin(i * 1.7));
  const pathOf = (signals: Float64Array) => {
    const capital = Float64Array.from(closes, () => 1);
    for (let i = 1; i < capital.length; i++)
      capital[i] = (capital[i - 1] ?? 1) * (1 + (signals[i - 1] ?? 0) * ((closes[i] ?? 1) / (closes[i - 1] ?? 1) - 1));
    return { capital, metrics: { totalReturn: 0 } } as Parameters<typeof held>[0];
  };
  for (const rule of [
    { family: "crossings", short: 5, long: 40, peek: true },
    { family: "momentum", bars: 20, peek: true },
  ] as const) {
    const signals = signalsOf(rule);
    const full = signals(closes);
    const story = leakStory(pathOf(full), pathOf(signalsOf({ ...rule, peek: false })(closes)), closes, 53);
    const from = story.day - story.withFuture.length;
    const sides = (row: Float64Array) => [...row.slice(from, story.day)].map(Math.sign);
    expect(story.day).toBeGreaterThan(53);
    expect(story.withFuture).toEqual(sides(full));
    expect(story.without).toEqual(sides(signals(closes.slice(0, story.day))));
    expect(story.without.at(-1)).toBe(-(story.withFuture.at(-1) ?? 0));
  }
});

test("luck is counted and halved as the texts say", () => {
  expect(above([1, 2, 3], 2)).toBe(1);
  expect(middle(Float64Array.of(3, 1, 2))).toBe(2);
});

const judgement = (values: readonly (readonly [MethodName, boolean, boolean])[]): Judgement => {
  const methods = values.map(([name, againstLuck, decides]): Method => ({
    name,
    againstLuck,
    decides,
    value: againstLuck ? 0.01 : 0.6,
    threshold: 0.05,
  }));
  const conclusion = methods.every((one) => one.againstLuck || !one.decides)
    ? "not explained by luck alone"
    : "consistent with luck";
  return { kind: "judgement", methods, conclusion } as unknown as Judgement;
};

test("only the methods that decide can disagree, and the other one is still told", () => {
  const [reality, deflated, fit] = ["reality check", "deflated Sharpe ratio", "probability of overfitting"] as const;
  const split = judgement([[reality, true, true], [deflated, false, true], [fit, false, false]]);
  expect([isSplit(split), dissent(split)]).toEqual([true, null]);
  const beyond = judgement([[reality, true, true], [deflated, true, true], [fit, false, false]]);
  expect([isSplit(beyond), dissent(beyond)]).toEqual([false, "luck"]);
  const luck = judgement([[reality, false, true], [deflated, false, true], [fit, true, false]]);
  expect([isSplit(luck), dissent(luck)]).toEqual([false, "beyond"]);
  const clear = judgement([[reality, false, true], [deflated, false, true], [fit, false, false]]);
  expect([isSplit(clear), dissent(clear)]).toEqual([false, null]);
});

test("a rule is asked for once, and the leak is told day by day", async () => {
  const engine = standin();
  const run = vi.spyOn(engine, "run");
  const lab = new Lab(() => engine);
  const desk = { study: "a", place: { kind: "made", world: LUCKY.world } } as const;
  await lab.results(desk, LUCKY.tried);
  await lab.results(desk, LUCKY.tried);
  expect(run).toHaveBeenCalledTimes(1);
  const rule = LUCKY.tried[0];
  if (rule === undefined) throw new Error("There is no rule");
  const judged = distinct(LUCKY.tried.map(honest));
  const answer = await check(lab, desk, rule, judged, {});
  expect(answer.report.outcome).toBe("leak");
  expect(answer.leak?.withFuture.at(-1)).not.toBe(answer.leak?.without.at(-1));
  // Each setting with and without the future is two tries.
  expect(answer.trials).toBe(168);
  const { verdict, rule: chosen } = await open(lab, desk, judged, {});
  expect(verdict).toMatchObject({ kind: "judgement", trials: 168 });
  expect(judged).toContainEqual(chosen);
});

test("a verdict is about the engine's choice from all honest tries, in one question", async () => {
  const engine = standin();
  const audit = vi.spyOn(engine, "audit");
  const lab = new Lab(() => engine);
  const desk = { study: "a", place } as const;
  const [bad, good] = [start("band-reversal", false), start("momentum", false)];
  const tried = [bad, good, start("breakouts", true)];
  expect(candidates(tried, bad)).toEqual([bad, good]);
  await lab.results(desk, tried);
  const one = await open(lab, desk, candidates(tried, bad), {});
  const other = await open(lab, desk, candidates(tried, good), {});
  expect(one.rule).toEqual(other.rule);
  // The new data are opened once, whichever rule was asked about, and with all tries counted.
  expect(audit.mock.calls.map(([request]) => request.openFinal)).toEqual([true]);
  expect(one.verdict).toMatchObject({ trials: 3 });
});

test("a new engine is told what was tried and opened before", async () => {
  let asked: unknown[] = [];
  const lab = new Lab(() => {
    const engine = standin();
    const audit = engine.audit.bind(engine);
    const run = engine.run.bind(engine);
    asked = [];
    engine.audit = (request, options) => {
      asked.push(["audit", request.openFinal]);
      return audit(request, options);
    };
    engine.run = (request, options) => {
      asked.push(["run", request.rules.length]);
      return run(request, options);
    };
    return engine;
  });
  const desk = { study: "a", place } as const;
  const rules = [honest(start("momentum", false)), honest(start("breakouts", false))];
  await lab.results(desk, rules);
  await open(lab, desk, rules, {});
  lab.restart();
  await lab.results({ study: "b", place }, [start("crossings", false)]);
  expect(asked).toEqual([
    ["run", 2],
    ["audit", true],
    ["run", 1],
  ]);
});

test("an answer is cancelled only when nobody waits for it, and never handed on afterwards", async () => {
  const lab = new Lab(() => standin());
  const signals: AbortSignal[] = [];
  const ask = (_: Engine, { signal }: Options) =>
    new Promise<number>((resolve, reject) => {
      if (signal === undefined) throw new Error("There is no signal");
      signals.push(signal);
      signal.addEventListener("abort", () => {
        // The engine needs a moment to say so.
        setTimeout(() => {
          reject(new Error("cancelled"));
        }, 20);
      });
      setTimeout(() => {
        resolve(signals.length);
      }, 400);
    });
  const [one, two, three] = [new AbortController(), new AbortController(), new AbortController()];
  const first = lab.keep("x", ask, { signal: one.signal });
  const second = lab.keep("x", ask, { signal: two.signal });
  await vi.waitFor(() => {
    expect(signals).toHaveLength(1);
  });
  one.abort();
  await expect(first).rejects.toThrow();
  expect(signals[0]?.aborted).toBe(false);
  two.abort();
  await expect(second).rejects.toThrow();
  expect(signals[0]?.aborted).toBe(true);
  await expect(lab.keep("x", ask, { signal: three.signal })).resolves.toBe(2);
});

test("only a few races and pictures of luck are kept, and prices can be released", async () => {
  const engine = standin();
  const forget = vi.spyOn(engine, "forget");
  const lab = new Lab(() => engine);
  for (let i = 0; i < 9; i++) await lab.keep(`race ${String(i)}`, () => Promise.resolve(i));
  expect(lab.size).toBe(2);
  for (let i = 0; i < 90; i++) await lab.keep(`luck ${String(i)}`, () => Promise.resolve(i));
  expect(lab.size).toBe(42);
  const { id } = await lab.market(place);
  await lab.release(place);
  expect(forget).toHaveBeenCalledWith(id);
  expect(lab.size).toBe(42);
  // It is made again when somebody comes back, and its tries are still known.
  await expect(lab.results({ study: "a", place }, [start("momentum", false)])).resolves.toHaveLength(1);
});

test("the forecast outlives the worker, because it may not be there a second time", async () => {
  let started = 0;
  const lab = new Lab(() => standin(started++ === 0 ? {} : { forecast: "missing" }));
  const ask = () => lab.keep("forecast", (engine) => engine.forecast());
  await expect(ask()).resolves.toMatchObject({ kind: "forecast" });
  lab.restart();
  await expect(ask()).resolves.toMatchObject({ kind: "forecast" });
  await lab.engine();
  expect(started).toBe(2);
});

test("a failed answer is not kept, and a lab without an engine says so", async () => {
  let calls = 0;
  const lab = new Lab(() => standin());
  const ask = () => {
    calls += 1;
    return calls === 1 ? Promise.reject(new Error("once")) : Promise.resolve(7);
  };
  await expect(lab.keep("x", ask)).rejects.toThrow("once");
  await expect(lab.keep("x", ask)).resolves.toBe(7);
  const none = new Lab(() => {
    throw new Error("no worker");
  });
  await expect(none.study("a")).rejects.toMatchObject({ trouble: "worker-missing" });
});

test("a new engine is used after a restart, and the old one is closed", async () => {
  const engines: Engine[] = [];
  const lab = new Lab(() => {
    const engine = standin();
    engines.push(engine);
    return engine;
  });
  const first = await lab.engine();
  const close = vi.spyOn(first, "close");
  lab.restart();
  await lab.study("a");
  expect(close).toHaveBeenCalledOnce();
  expect(engines).toHaveLength(2);
});

afterEach(() => {
  vi.useRealTimers();
});

test("the page waits as long as there is progress, and gives up after silence", async () => {
  vi.useFakeTimers();
  let tell: (() => void) | undefined;
  const answer = watched(
    ({ onProgress }) => {
      tell = () => onProgress?.({ stage: "luck", done: 1, total: 2 });
      return new Promise<never>(() => undefined);
    },
    new AbortController().signal,
  );
  const end = vi.fn();
  answer.catch(end);
  await vi.advanceTimersByTimeAsync(9000);
  tell?.();
  await vi.advanceTimersByTimeAsync(9000);
  expect(end).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1001);
  expect(end.mock.calls[0]?.[0]).toBeInstanceOf(LabError);
  expect(end.mock.calls[0]?.[0]).toMatchObject({ trouble: "worker-timeout" });
});

test("a question that waits behind another one takes the work on that one as a sign of life", async () => {
  vi.useFakeTimers();
  const engine = standin();
  let tell: (() => void) | undefined;
  engine.audit = (_, options) => {
    tell = () => options?.onProgress?.({ stage: "tests", done: 1, total: 2 });
    return new Promise<never>(() => undefined);
  };
  const lab = new Lab(() => engine);
  void (await lab.engine()).audit({} as AuditRequest);
  const answer = watched(() => new Promise<never>(() => undefined), new AbortController().signal, { lab });
  const end = vi.fn();
  answer.catch(end);
  for (let i = 0; i < 4; i++) {
    await vi.advanceTimersByTimeAsync(9000);
    tell?.();
  }
  expect(end).not.toHaveBeenCalled();
  // An answer to anybody is a sign as well.
  await vi.advanceTimersByTimeAsync(9000);
  await (await lab.engine()).openStudy();
  await vi.advanceTimersByTimeAsync(9000);
  expect(end).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1001);
  expect(end).toHaveBeenCalledOnce();
});

test("lines of a file are plain, short text without hidden characters", async () => {
  const file = new File([`a,b\r\n=1+1,\u202E9\n${"x".repeat(500)}`], "x.csv");
  const lines = await linesOf(file, [1, 2, 3, 9]);
  expect(lines.get(1)).toBe("a,b");
  expect(lines.get(2)).toBe("=1+1,\uFFFD9");
  expect(lines.get(3)).toHaveLength(121);
  expect(lines.has(9)).toBe(false);
});
