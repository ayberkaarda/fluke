/*
 * TEST DATA. A stand-in for the engine, for development and for the browser tests of the page.
 *
 * It answers with the same types as the engine, but its numbers are made up: luck comes from a
 * formula and not from 1,000 markets, the verdict from a few rough rules, and the forecast from a
 * random generator. Nothing in this folder is part of the published site.
 */
import type {
  AuditRequest,
  AuditResult,
  CsvProblem,
  CsvResult,
  Engine,
  ForecastData,
  HonestRule,
  Leak,
  LookAheadReport,
  LuckRequest,
  LuckResult,
  MarketId,
  MarketInfo,
  Method,
  Options,
  Path,
  RaceRequest,
  RaceResult,
  RacePart,
  Rule,
  RunRequest,
  RunResult,
  StudyId,
  Truth,
  World,
} from "../src/engine/api.ts";
import { honest, nameOf } from "../src/lab/rules.ts";

export interface Behaviour {
  /** Milliseconds before each answer. */
  readonly delay?: number;
  /** A question that is never answered, or always with an error. */
  readonly silent?: keyof Engine;
  readonly broken?: keyof Engine;
  readonly verdict?: "disagree" | "luck" | "beyond" | "too-few-bars" | "opened-before";
  /** "weak" is a model that keeps none of its promises. */
  readonly forecast?: "missing" | "unreadable" | "weak" | "uneven";
}

interface Market {
  readonly info: MarketInfo;
  readonly closes: Float64Array;
  readonly truth: Truth;
}

export const random = (seed: number) => {
  let state = seed | 0;
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
const normal = (next: () => number) => () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
const at = (values: ArrayLike<number>, i: number) => values[i] ?? 0;

/** The value that a standard normal variable stays below with this probability. */
function quantile(share: number): number {
  let low = -8;
  let high = 8;
  for (let i = 0; i < 50; i++) {
    const middle = (low + high) / 2;
    if (below(middle) < share) low = middle;
    else high = middle;
  }
  return low;
}

function below(value: number): number {
  const t = 1 / (1 + 0.2316419 * Math.abs(value));
  const tail =
    0.3989422804 *
    Math.exp((-value * value) / 2) *
    t *
    (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return value > 0 ? 1 - tail : tail;
}

export function make(world: World): Market {
  const count = world.searchReturns + world.finalReturns + 1;
  const volatility = world.volatility ?? 0.01;
  const shock = normal(random(world.seed));
  const closes = new Float64Array(count);
  closes[0] = 100;
  for (let t = 1; t < count; t++) {
    let move = shock() * volatility;
    if (world.signal !== undefined) {
      const side = t - 1 < world.signal.bars ? 0 : Math.sign(at(closes, t - 1) - at(closes, t - 1 - world.signal.bars));
      move += (side * world.signal.sharpe * volatility) / Math.sqrt(252);
    }
    closes[t] = at(closes, t - 1) * (1 + move);
  }
  const day = 86_400_000;
  const times = Float64Array.from({ length: count }, (_, i) => Date.UTC(2015, 0, 1) + i * day);
  const id = JSON.stringify(world) as MarketId;
  return {
    closes,
    truth: { hasSignal: world.signal !== undefined, signal: world.signal ?? null, sharpe: world.signal?.sharpe ?? 0 },
    info: infoOf(id, "synthetic", "test data", closes, times, world.searchReturns),
  };
}

function infoOf(
  id: MarketId,
  source: MarketInfo["source"],
  name: string,
  closes: Float64Array,
  times: Float64Array,
  searchReturns: number,
  findings: MarketInfo["findings"] = [],
): MarketInfo {
  return {
    id,
    source,
    name,
    searchReturns,
    finalReturns: closes.length - 1 - searchReturns,
    barsPerYear: 252,
    searchTimes: times.slice(0, searchReturns + 1),
    searchCloses: closes.slice(0, searchReturns + 1),
    firstTime: at(times, 0),
    lastTime: at(times, times.length - 1),
    findings,
    moreFindings: 0,
  };
}

function signals(rule: Rule, closes: Float64Array): Float64Array {
  const n = closes.length;
  const out = new Float64Array(n);
  const peek = rule.peek === true ? 1 : 0;
  const close = (t: number) => at(closes, Math.min(n - 1, Math.max(0, t)));
  const mean = (end: number, bars: number) => {
    let sum = 0;
    for (let i = end - bars + 1; i <= end; i++) sum += close(i);
    return sum / bars;
  };
  if (rule.family === "coin-flips") {
    const toss = random(rule.seed * 7919 + rule.coin * 104729);
    let side = 1;
    for (let t = 0; t < n; t++) {
      if (t % rule.hold === 0) side = toss() < 0.5 ? 1 : -1;
      out[t] = side;
    }
    return out;
  }
  let held = 0;
  for (let t = 0; t < n; t++) {
    const now = t + peek;
    if (rule.family === "crossings") {
      if (t >= rule.long - 1) held = mean(now, rule.short) > mean(now, rule.long) ? 1 : -1;
    } else if (rule.family === "momentum") {
      if (t >= rule.bars) held = Math.sign(close(now) - close(now - rule.bars));
    } else if (rule.family === "breakouts") {
      if (t >= rule.bars) {
        const before = closes.subarray(Math.min(n - rule.bars, now - rule.bars), Math.min(n, now));
        if (close(now) > Math.max(...before)) held = 1;
        else if (close(now) < Math.min(...before)) held = -1;
      }
    } else if (t >= rule.bars) {
      const middle = mean(now, rule.bars);
      let square = 0;
      for (let i = now - rule.bars + 1; i <= now; i++) square += (close(i) - middle) ** 2;
      const reach = rule.width * Math.sqrt(square / (rule.bars - 1));
      if (close(now) < middle - reach) held = 1;
      else if (close(now) > middle + reach) held = -1;
      else if (held * (close(now) - middle) >= 0) held = 0;
    }
    out[t] = held;
  }
  return out;
}

export function path(rule: Rule, closes: Float64Array, from: number, returns: number, cost: number): Path {
  const held = signals(rule, closes);
  const capital = new Float64Array(returns + 1);
  capital[0] = 1;
  let before = 0;
  let sum = 0;
  let square = 0;
  let paid = 0;
  for (let i = 0; i < returns; i++) {
    const t = from + i;
    const now = at(held, t);
    const net = now * (at(closes, t + 1) / at(closes, t) - 1) - Math.abs(now - before) * cost;
    paid += Math.abs(now - before) * cost;
    before = now;
    capital[i + 1] = at(capital, i) * (1 + net);
    sum += net;
    square += net * net;
  }
  const mean = sum / returns;
  const spread = Math.sqrt((square - returns * mean * mean) / (returns - 1));
  const total = at(capital, returns) - 1;
  return {
    capital,
    metrics: {
      totalReturn: total,
      annualReturn: (1 + total) ** (252 / returns) - 1,
      annualVolatility: spread * Math.sqrt(252),
      sharpe: (mean / spread) * Math.sqrt(252),
      maxDrawdown: 0,
      annualTurnover: 0,
      exposure: 1,
      costs: paid,
      ruined: false,
    },
  };
}

/** Luck by a formula: the best of more tries stands further to the right and varies less. */
export function luck(rules: readonly HonestRule[], worlds: number, returns: number, first: number): LuckResult {
  const tries = Math.max(1, rules.length ** 0.4);
  const spread = 0.0108 * Math.sqrt(returns);
  const next = random(first + returns);
  const order = Array.from({ length: worlds }, (_, i) => i).sort(() => next() - 0.5);
  const value = (share: number, count: number) => Math.exp(spread * quantile(share ** (1 / count)) - 0.04) - 1;
  const best = Float64Array.from(order, (i) => value((i + 0.5) / worlds, tries));
  const single = Float64Array.from(order, (i) => value((i + 0.5) / worlds, 1));
  const places = 37;
  const steps = Uint32Array.from({ length: places }, (_, i) => Math.round((i / (places - 1)) * returns));
  const grow = (end: number) => Float64Array.from(steps, (step) => (1 + end) ** Math.sqrt(step / returns));
  const paths = new Float32Array(Math.min(100, worlds) * places);
  for (let w = 0; w * places < paths.length; w++) {
    const shock = normal(random(first * 31 + w));
    const walk = [0];
    for (let i = 1; i < places; i++) walk.push((walk[i - 1] ?? 0) + (shock() * spread) / 6);
    const end = Math.log(1 + at(best, w * 9));
    steps.forEach((step, i) => {
      const share = step / returns;
      paths[w * places + i] = Math.exp((walk[i] ?? 0) - share * (walk[places - 1] ?? 0) + share * end);
    });
  }
  return {
    worlds,
    source: "other-markets",
    best,
    single,
    band: { at: steps, low: grow(value(0.05, tries)), high: grow(value(0.95, tries)) },
    paths,
  };
}

function lookAhead(rules: readonly Rule[], market: Market): LookAheadReport {
  const closes = market.info.searchCloses;
  let first: Leak | null = null;
  for (const [place, rule] of rules.entries()) {
    if (rule.peek !== true) continue;
    const seen = signals(rule, closes);
    const clean = signals(honest(rule), closes);
    const bar = seen.findIndex((value, t) => value !== clean[t]);
    if (bar >= 0 && (first === null || bar < first.bar))
      first = { method: "future taken away", rule: place, bar, known: bar + 1, size: Math.abs(at(seen, bar) - at(clean, bar)) };
  }
  return { outcome: first === null ? "nothing-found" : "leak", places: 50, first, largest: first, changes: first === null ? 0 : 1 };
}

const COST = 0.001;

function judge(request: AuditRequest, market: Market, trials: number, openings: number, how: Behaviour): AuditResult {
  const { closes, info } = market;
  const count = { trials, inMarket: trials, finalOpenings: openings };
  const report = lookAhead(request.rules, market);
  if (report.outcome === "leak")
    return { verdict: { kind: "no-verdict", reason: "uses bars that were not known yet", steps: [] }, curves: null, lookAhead: report, count };
  const all = request.rules.map((rule) => ({ rule: honest(rule), net: path(honest(rule), closes, 0, info.searchReturns, COST) }));
  const best = all.reduce((a, b) => (b.net.metrics.sharpe > a.net.metrics.sharpe ? b : a));
  const claimed = path(best.rule, closes, 0, info.searchReturns, 0);
  const tooFew = how.verdict === "too-few-bars" || info.searchReturns < 500;
  const fresh = request.openFinal && !tooFew ? path(best.rule, closes, info.searchReturns, info.finalReturns, COST) : null;
  const curves = { rule: best.rule, claimed, known: claimed, paid: best.net, fresh };
  if (tooFew)
    return { verdict: { kind: "no-verdict", reason: "too few bars", steps: [] }, curves, lookAhead: report, count };
  const worthy = how.verdict === "beyond" || (how.verdict !== "luck" && market.truth.hasSignal && best.net.metrics.sharpe > 1.2);
  const split = how.verdict === "disagree";
  const method = (name: Method["name"], value: number, decides: boolean): Method => ({
    name,
    value,
    threshold: 0.05,
    againstLuck: value <= 0.05,
    decides,
  });
  const enough = request.rules.length >= 10;
  const methods = [
    method("reality check", worthy || split ? 0.012 : 0.283, true),
    method("deflated Sharpe ratio", worthy || split ? 0.024 : 0.301, true),
    ...(enough ? [method("probability of overfitting", worthy ? 0.03 : 0.61, false)] : []),
    ...(fresh === null ? [] : [method("new data", worthy ? 0.021 : 0.64, true)]),
  ];
  const against = methods.filter((one) => one.againstLuck).length;
  const estimate = { value: 1, low: 0, high: 2 };
  return {
    curves,
    lookAhead: report,
    count,
    verdict: {
      kind: "judgement",
      conclusion: methods.every((one) => one.againstLuck || !one.decides) ? "not explained by luck alone" : "consistent with luck",
      rule: best.rule,
      variant: 0,
      methods,
      tooFewForOverfitting: !enough,
      disagreement: against > 0 && against < methods.length,
      steps: [{ name: "costs", before: estimate, after: estimate }],
      returns: info.searchReturns,
      costs: request.costs,
      trials,
      effectiveTrials: Math.max(1, trials * 0.4),
      luckSharpe: 1,
      final: fresh === null ? null : { opened: 0, earlier: 0, known: 0, isNew: how.verdict !== "opened-before", now: true },
    },
  };
}

function runRace(request: RaceRequest, market: Market): RaceResult {
  const { closes, info } = market;
  const rules = request.rules.length;
  const part = (from: number, returns: number): RacePart => {
    const capital = new Float32Array((returns + 1) * rules);
    const goodMonths = new Uint16Array(rules);
    const months = Math.floor(returns / request.month);
    request.rules.forEach((rule, r) => {
      const run = path(rule, closes, from, returns, COST).capital;
      for (let t = 0; t <= returns; t++) capital[t * rules + r] = at(run, t);
      for (let m = 0; m < months; m++)
        if (at(run, (m + 1) * request.month) > at(run, m * request.month)) goodMonths[r] = at(goodMonths, r) + 1;
    });
    const end = returns * rules;
    const ranking = Uint32Array.from({ length: rules }, (_, i) => i).sort((a, b) => at(capital, end + b) - at(capital, end + a));
    return { returns, capital, ranking, months, goodMonths };
  };
  const old = part(0, info.searchReturns);
  return {
    rules,
    old,
    fresh: part(info.searchReturns, info.finalReturns),
    winner: at(old.ranking, 0),
    count: { trials: rules, inMarket: rules, finalOpenings: 1 },
  };
}

function forecast(kind: "good" | "weak" | "uneven"): ForecastData {
  const [weak, uneven] = [kind === "weak", kind === "uneven"];
  const next = random(12);
  const shock = normal(next);
  const periods = Array.from({ length: 60 }, (_, i) => {
    const calm = 0.017 + 0.011 * Math.sin(i / 7) + 0.006 * Math.sin(i / 2.3);
    const middle = 0.5 + (next() - 0.5) * 0.14;
    const [low, high] = [middle - 0.05, middle + 0.05];
    const range = (promised: number, width: number) => ({ promised, low: -width * calm, high: width * calm });
    return {
      result: Math.round(shock() * calm * 1000) / 1000,
      ranges: [range(0.9, 1.65), range(0.8, 1.28), range(0.5, 0.67)],
      rise: { low, high },
      opinion: low > 0.5 ? ("up" as const) : high < 0.5 ? ("down" as const) : ("none" as const),
    };
  });
  const cover = (regime: "all" | "calm" | "usual" | "stormy", promised: number, kept: number, count: number) => ({
    regime,
    promised,
    kept,
    periods: count,
  });
  return {
    version: 1,
    unit: "week",
    first: 101,
    periods,
    coverage: [
      cover("all", 0.5, 497, 1000),
      cover("all", 0.8, 803, 1000),
      cover("all", 0.9, weak ? 851 : 896, 1000),
      cover("all", 0.95, 944, 1000),
      cover("calm", 0.9, uneven ? 285 : 296, 333),
      cover("usual", 0.9, 303, 333),
      cover("stormy", 0.9, uneven ? 308 : 297, 334),
    ],
    abstention: [
      { answered: 100, right: 58 },
      { answered: 220, right: 124 },
      { answered: 400, right: 222 },
      { answered: 700, right: 370 },
      { answered: 1000, right: 516 },
    ],
    alwaysUp: { answered: 1000, right: 508 },
    opinions: weak ? { answered: 400, right: 199 } : { answered: 400, right: 222 },
    learned: 700,
    commit: "test-data",
    seed: 12,
  };
}

/** Enough of a reader to reach every state of the page. The engine has the real one. */
export async function read(file: Blob, name: string): Promise<{ readonly result: CsvResult; readonly market: Market | null }> {
  const refuse = (problems: readonly CsvProblem[], more = 0) =>
    ({ result: { kind: "refused", problems: problems.slice(0, 20), more: more + Math.max(0, problems.length - 20) }, market: null }) as const;
  const text = await file.text();
  if (text.includes("\0") || text.includes("\uFFFD")) return refuse([{ line: 1, code: "not-text" }]);
  const [header = "", ...rows] = text.trimEnd().split(/\r?\n/);
  const names = header.split(",").map((one) => one.trim().toLowerCase());
  const [date, close] = [names.indexOf("date"), names.indexOf("close")];
  if (close < 0) return refuse([{ line: 1, code: "column-missing", column: "close" }]);
  const problems: CsvProblem[] = [];
  const findings: { kind: "duplicate" | "price-jump"; time: number; number: number }[] = [];
  const seen: { time: number; value: number; line: number }[] = [];
  rows.forEach((row, i) => {
    const line = i + 2;
    const cells = row.split(",");
    const last = seen[seen.length - 1];
    const time = Date.parse(cells[date] ?? "");
    const value = Number(cells[close]);
    if (cells.length !== names.length) problems.push({ line, code: "wrong-number-of-values", number: cells.length });
    else if (!/^\d{4}-\d\d-\d\d$/.test(cells[date] ?? "") || Number.isNaN(time))
      problems.push({ line, code: "not-a-time", column: "time", text: (cells[date] ?? "").slice(0, 30) });
    else if (Number.isNaN(value)) problems.push({ line, code: "not-a-number", column: "close", text: (cells[close] ?? "").slice(0, 30) });
    else if (value <= 0) problems.push({ line, code: "price-out-of-range", column: "close", text: cells[close] ?? "" });
    else if (last?.time === time && last.value !== value)
      problems.push({ line, code: "other-prices-for-the-same-time", other: last.line });
    else if (last?.time === time) findings.push({ kind: "duplicate", time, number: line });
    else {
      if (last !== undefined && Math.abs(value / last.value - 1) > 0.2)
        findings.push({ kind: "price-jump", time, number: Math.round(Math.abs(value / last.value - 1) / 0.008) });
      seen.push({ time, value, line });
    }
  });
  if (problems.length > 0) return refuse(problems);
  if (seen.length < 100) return refuse([{ line: 1, code: "too-few-rows" }]);
  const closes = Float64Array.from(seen, (one) => one.value);
  const times = Float64Array.from(seen, (one) => one.time);
  // The same prices are the same market, as in the engine.
  const id = `file ${String(closes.length)} ${String(closes.reduce((all, one) => (all * 31 + one) % 1e9, 7))}` as MarketId;
  const fresh = Math.floor(seen.length * 0.4);
  const known = seen.length - (fresh < 100 ? 0 : fresh);
  const info = infoOf(id, "own-file", name, closes, times, known - 1, findings);
  return {
    result: { kind: "market", market: info, rows: rows.length },
    market: { info, closes, truth: { hasSignal: false, signal: null, sharpe: 0 } },
  };
}

export function standin(how: Behaviour = {}): Engine {
  const markets = new Map<string, Market>();
  const studies = new Map<string, Set<string>>();
  let openings = 0;
  const get = (id: MarketId) => {
    const market = markets.get(id);
    if (market === undefined) throw new Error("There is no such market");
    return market;
  };
  const wait = (time: number) => new Promise((done) => setTimeout(done, time));
  const count = (study: StudyId, rules: readonly Rule[]) => {
    const tried = studies.get(study);
    if (tried === undefined) throw new Error("There is no such study");
    for (const rule of rules) tried.add(nameOf(rule));
    return tried.size;
  };
  const guard = async (name: keyof Engine, options?: Options) => {
    if (how.silent === name) await new Promise(() => undefined);
    if (how.broken === name) throw new Error("This is a test of the state of an error");
    if (how.delay !== undefined) await wait(how.delay);
    options?.signal?.throwIfAborted();
  };
  return {
    async openStudy() {
      await guard("openStudy");
      const id = `study ${String(studies.size)}` as StudyId;
      studies.set(id, new Set());
      return id;
    },
    count: (study) => Promise.resolve({ trials: count(study, []), inMarket: count(study, []), finalOpenings: openings }),
    async makeMarket(world) {
      await guard("makeMarket");
      const market = make(world);
      markets.set(market.info.id, market);
      return market.info;
    },
    truth: (id) => Promise.resolve(get(id).truth),
    async readCsv(file, name) {
      await guard("readCsv");
      const { result, market } = await read(file, name);
      if (market !== null) markets.set(market.info.id, market);
      return result;
    },
    async run(request: RunRequest, options): Promise<RunResult> {
      await guard("run", options);
      const { closes, info } = get(request.market);
      const trials = count(request.study, request.rules);
      const rules = request.rules.map((rule) => ({
        rule,
        gross: path(rule, closes, 0, info.searchReturns, 0),
        net: path(rule, closes, 0, info.searchReturns, COST),
        seenBefore: false,
      }));
      const first = rules[0];
      if (first === undefined) throw new Error("There are no rules");
      return { rules, buyAndHold: first.net, count: { trials, inMarket: trials, finalOpenings: openings } };
    },
    async race(request, options) {
      await guard("race", options);
      return runRace(request, get(request.market));
    },
    async luck(request: LuckRequest, options) {
      await guard("luck", options);
      const { info } = get(request.market);
      const answer = luck(
        request.rules,
        request.worlds,
        request.period === "search" ? info.searchReturns : info.finalReturns,
        info.searchReturns + request.rules.length,
      );
      // Prices of a file take longer, so that the growing pile can be seen.
      const parts = info.source === "own-file" ? 25 : 1;
      for (let i = 0; i < parts; i++) {
        if (parts > 1) await wait(40);
        options?.signal?.throwIfAborted();
        const from = Math.round((i / parts) * request.worlds);
        const done = Math.round(((i + 1) / parts) * request.worlds);
        options?.onProgress?.({ stage: "luck", done, total: request.worlds, values: answer.best.slice(from, done) });
      }
      return answer;
    },
    async lookAhead(request, options) {
      await guard("lookAhead", options);
      return lookAhead(request.rules, get(request.market));
    },
    async audit(request, options) {
      await guard("audit", options);
      if (request.openFinal) openings++;
      return judge(request, get(request.market), count(request.study, request.rules.map(honest)), openings, how);
    },
    async forecast() {
      await guard("forecast");
      if (how.forecast === "missing" || how.forecast === "unreadable") return { kind: how.forecast };
      return { kind: "forecast", data: forecast(how.forecast ?? "good") };
    },
    forget(id) {
      markets.delete(id);
      return Promise.resolve();
    },
    close: () => undefined,
  };
}
