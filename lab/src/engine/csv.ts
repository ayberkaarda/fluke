/**
 * Reads a CSV file of the user, a port of `fluke.data.tables` and `fluke.data.checks`. The file is
 * hostile input: everything is limited, and what stands in it is only ever text.
 */
import { type CsvProblem, type CsvProblemCode, type Finding, LIMITS } from "./api.ts";
import type { Bars } from "./bars.ts";
import type { Pulse } from "./pulse.ts";

const COLUMNS = ["open", "high", "low", "close", "volume"] as const;
const TIME_NAMES = ["time", "date", "datetime", "timestamp", "open time", "open_time"];
const NUMBER = /^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]{1,3})?$/;
const EPOCH = /^[0-9]{9,16}$/;
/** How many of the units of a time with so many digits are a second. */
const UNITS = new Map([[9, 1], [10, 1], [12, 1000], [13, 1000], [15, 1e6], [16, 1e6]]);
/** The first and the last moment that Python can write down. */
const FIRST = -62_135_596_800_000;
const LAST = 253_402_300_800_000;
/** Empty lines after which the work may be stopped. */
const EMPTY = 10_000;
const MOMENT =
  /^([0-9]{4})(?:-([0-9]{2})-([0-9]{2})|([0-9]{2})([0-9]{2}))(?:[T ]([0-9]{2})(?:(:?)([0-9]{2})(?:\7([0-9]{2})(?:[.,]([0-9]+))?)?)?(?:(Z)|([+-])([0-9]{2}):?([0-9]{2})?)?)?$/;
const MIN_PRICE = 1e-100;
const MAX = 1e100;
const MAX_MOVE = 1000;
const YEAR = 31_557_600_000;
const DAY = 86_400_000;
const MAX_BARS_PER_YEAR = 1_000_000;
const JUMP = 20;

export interface Table {
  readonly bars: Bars;
  readonly barsPerYear: number;
  readonly findings: readonly Finding[];
}

export type Reading =
  | ({ readonly kind: "table" } & Table)
  | { readonly kind: "refused"; readonly problems: readonly CsvProblem[]; readonly more: number };

/** The file has to be given up here. */
class Stop extends Error {}

class Problems {
  readonly #all: CsvProblem[] = [];
  #count = 0;

  add(line: number | null, code: CsvProblemCode, more: Omit<CsvProblem, "line" | "code"> = {}): void {
    this.#count++;
    // Only the first lines are shown, but problems of a later check can belong to earlier lines.
    if (this.#all.length < 10 * LIMITS.csvRows) this.#all.push({ line, code, ...more });
  }

  stop(line: number | null, code: CsvProblemCode, more: Omit<CsvProblem, "line" | "code"> = {}): never {
    this.add(line, code, more);
    throw new Stop();
  }

  get any(): boolean {
    return this.#count > 0;
  }

  get answer(): Reading {
    const problems = this.#all.sort((a, b) => (a.line ?? 0) - (b.line ?? 0)).slice(0, LIMITS.csvProblems);
    return { kind: "refused", problems, more: this.#count - problems.length };
  }
}

export async function readTable(content: Uint8Array, pulse: Pulse): Promise<Reading> {
  const problems = new Problems();
  try {
    if (content.length > LIMITS.csvBytes) problems.stop(null, "file-too-large", { number: LIMITS.csvBytes });
    const table = await parse(content, problems, pulse);
    if (table && !problems.any) return { kind: "table", ...table };
  } catch (error) {
    if (!(error instanceof Stop)) throw error;
  }
  return problems.answer;
}

/** A value for a message: short and without control characters. */
export function shown(value: string): string {
  return Array.from(value.slice(0, 30), (sign) =>
    /[\p{C}\p{Z}]/u.test(sign) && sign !== " " ? `\\u{${sign.codePointAt(0)!.toString(16)}}` : sign,
  ).join("");
}

function decode(content: Uint8Array, problems: Problems): string {
  const decoder = new TextDecoder("utf-8", { fatal: true });
  try {
    const text = decoder.decode(content);
    const zero = text.indexOf("\0");
    if (zero < 0) return text;
    return problems.stop(text.slice(0, zero).split("\n").length, "not-text");
  } catch (error) {
    if (error instanceof Stop) throw error;
    // No part of a longer character is a line break, so each line can be tried alone.
    let line = 1;
    for (let from = 0; ; line++) {
      const end = content.indexOf(10, from);
      try {
        decoder.decode(content.subarray(from, end < 0 ? content.length : end));
      } catch {
        break;
      }
      if (end < 0) break;
      from = end + 1;
    }
    return problems.stop(line, "not-text");
  }
}

interface Row {
  readonly line: number;
  readonly values: string[];
}

/** The records with the number of their last line. Empty lines are left out, but if there are many,
 * a null comes now and then. */
function* records(text: string, separator: string, problems: Problems): Generator<Row | null> {
  const breaks = /\r\n|\r|\n/g;
  let values: string[] = [];
  let value = "";
  let state: "start" | "plain" | "quoted" | "closed" = "start";
  let line = 0;
  for (let from = 0; from < text.length; ) {
    const end = breaks.exec(text);
    const to = end ? breaks.lastIndex : text.length;
    line++;
    if (to - from > LIMITS.csvLine) problems.stop(line, "line-too-long", { number: LIMITS.csvLine });
    const inner = end ? end.index : to;
    for (let i = from; i < inner; i++) {
      const sign = text[i]!;
      if (state === "quoted") {
        if (sign === '"') state = "closed";
        else value += sign;
      } else if (sign === separator) {
        values.push(value.trim());
        value = "";
        state = "start";
      } else if (state === "closed") {
        if (sign !== '"') problems.stop(line, "broken-quotes");
        value += sign; // Two quotes stand for one.
        state = "quoted";
      } else if (sign === '"' && state === "start") state = "quoted";
      else {
        value += sign;
        state = "plain";
      }
    }
    if (state === "quoted") value += text.slice(inner, to);
    else {
      if (to === inner ? values.length || state !== "start" : inner > from) {
        values.push(value.trim());
        yield { line, values };
      } else if (line % EMPTY === 0) yield null;
      values = [];
      value = "";
      state = "start";
    }
    from = to;
  }
  if (state === "quoted") problems.stop(line, "broken-quotes");
}

/** The one with which the header names a time and a close, or else a comma. */
function separatorOf(text: string): string {
  const header = text.slice(0, LIMITS.csvLine + 1).split(/\r|\n/, 1)[0] ?? "";
  for (const separator of [",", ";"]) {
    const names = header.split(separator).map((name) => name.replaceAll('"', "").trim().toLowerCase());
    if (names.includes("close") && names.some((name) => TIME_NAMES.includes(name))) return separator;
  }
  return header.includes(";") && !header.includes(",") ? ";" : ",";
}

function placesOf({ line, values }: Row, problems: Problems): Map<string, number> {
  if (values.length > LIMITS.csvColumns) problems.stop(line, "too-many-columns", { number: LIMITS.csvColumns });
  const places = new Map<string, number>();
  values.forEach((title, place) => {
    const lower = title.toLowerCase();
    const name = TIME_NAMES.includes(lower) ? "time" : lower;
    if (name !== "time" && !(COLUMNS as readonly string[]).includes(name)) return;
    if (places.has(name)) problems.stop(line, "column-twice", { column: name });
    places.set(name, place);
  });
  const missing = ["time", "close"].filter((name) => !places.has(name));
  for (const name of missing) problems.add(line, "column-missing", { column: name });
  if (missing.length) throw new Stop();
  return places;
}

/** Milliseconds since 1970, or NaN. A time without a zone is read as UTC. */
export function timeOf(value: string): number {
  const unit = EPOCH.test(value) ? UNITS.get(value.length) : undefined;
  if (unit !== undefined) return unit === 1 ? Number(value) * 1000 : Number(value) / (unit / 1000);
  const found = MOMENT.exec(value);
  if (!found) return NaN;
  const number = (i: number): number => Number(found[i] ?? 0);
  const [year, month, day] = [number(1), number(2) || number(4), number(3) || number(5)];
  const [hour, minute, second] = [number(6), number(8), number(9)];
  const [zoneHour, zoneMinute] = [number(13), number(14)];
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  const exists = year >= 1 && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
  if (!exists || hour > 23 || minute > 59 || second > 59 || zoneHour > 23 || zoneMinute > 59) return NaN;
  const part = Number(`0.${(found[10] ?? "0").slice(0, 6)}`) * 1000;
  const zone = (zoneHour * 60 + zoneMinute) * 60_000 * (found[12] === "-" ? -1 : 1);
  const moment = date.getTime() + ((hour * 60 + minute) * 60 + second) * 1000 + part - zone;
  return moment >= FIRST && moment < LAST ? moment : NaN;
}

interface Columns {
  readonly line: number[];
  readonly time: number[];
  readonly open: number[];
  readonly high: number[];
  readonly low: number[];
  readonly close: number[];
  readonly volume: number[];
}

async function parse(content: Uint8Array, problems: Problems, pulse: Pulse): Promise<Table | null> {
  const text = decode(content, problems);
  const rows = records(text, separatorOf(text), problems);
  let head = rows.next();
  while (!head.done && head.value === null) {
    await pulse.beat("reading", 0, LIMITS.csvRows);
    head = rows.next();
  }
  const titles = head.done || !head.value ? { line: 1, values: [] } : head.value;
  const places = placesOf(titles, problems);
  const table: Columns = { line: [], time: [], open: [], high: [], low: [], close: [], volume: [] };
  let count = 0;
  for (const row of rows) {
    if (!row) {
      await pulse.beat("reading", count, LIMITS.csvRows);
      continue;
    }
    const { line, values } = row;
    count++;
    if (count % 1000 === 0) await pulse.beat("reading", count, LIMITS.csvRows);
    if (count > LIMITS.csvRows) problems.stop(line, "too-many-rows", { number: LIMITS.csvRows });
    if (values.length !== titles.values.length) {
      problems.add(line, "wrong-number-of-values", { number: values.length });
      continue;
    }
    readRow(line, values, places, table, problems);
  }
  if (count < 2) problems.stop(titles.line, "too-few-rows");
  return table.line.length < 2 ? null : build(table, problems);
}

/** Take over one line, or list everything that is wrong in it. */
function readRow(line: number, values: string[], places: Map<string, number>, table: Columns, problems: Problems): void {
  const written = values[places.get("time")!]!;
  const time = timeOf(written);
  let good = !Number.isNaN(time);
  if (!good) problems.add(line, "not-a-time", { column: "time", text: shown(written) });
  const numbers = COLUMNS.map((column) => {
    const place = places.get(column);
    const value = place === undefined ? "" : values[place]!;
    if (value === "" && column !== "close") return NaN;
    const number = NUMBER.test(value) ? Number(value) : NaN;
    if (Number.isFinite(number)) return number;
    good = false;
    problems.add(line, "not-a-number", { column, text: shown(value) });
    return NaN;
  });
  // A line with a mistake keeps its place, so that the lines around it are not compared.
  table.line.push(good ? line : -line);
  table.time.push(time);
  COLUMNS.forEach((column, i) => table[column].push(numbers[i]!));
}

const isPrice = (value: number): boolean => value >= MIN_PRICE && value <= MAX;

/** Check the rows against each other and make bars of them. */
function build(table: Columns, problems: Problems): Table | null {
  const findings: Finding[] = [];
  const { line, time, open, high, low, close, volume } = table;
  // A line whose time cannot be read says nothing about the direction.
  const known = time.filter((moment) => !Number.isNaN(moment));
  if (known[0]! > known.at(-1)!) {
    for (const column of Object.values(table) as number[][]) column.reverse();
    findings.push({ kind: "reversed", time: time[0]! });
  }
  const keep: number[] = [];
  for (let i = 0; i < line.length; i++) {
    const own = line[i]!;
    if (own < 0) continue;
    checkRow(table, i, problems);
    const before = i > 0 && line[i - 1]! > 0 ? line[i - 1]! : null;
    if (before !== null) {
      const move = close[i]! / close[i - 1]!;
      if (isPrice(close[i]!) && isPrice(close[i - 1]!) && (move > MAX_MOVE || move < 1 / MAX_MOVE))
        problems.add(own, "move-too-large", { number: MAX_MOVE });
      if (time[i]! < time[i - 1]!) problems.add(own, "not-in-the-order-of-time", { other: before });
      if (time[i] === time[i - 1]) {
        const same = [open, high, low, close, volume].every((column) => Object.is(column[i]! + 0, column[i - 1]! + 0));
        if (!same) problems.add(own, "other-prices-for-the-same-time", { other: before });
        else findings.push({ kind: "duplicate", time: time[i]!, number: own });
        continue;
      }
    }
    keep.push(i);
  }
  if (problems.any) return null;
  if (keep.length < 2) problems.stop(line[0]!, "too-few-rows");
  const bars = {
    time: Float64Array.from(keep, (i) => time[i]!),
    close: Float64Array.from(keep, (i) => close[i]!),
    volume: Float64Array.from(keep, (i) => volume[i]!),
  };
  const barsPerYear = (keep.length - 1) / ((bars.time.at(-1)! - bars.time[0]!) / YEAR);
  if (barsPerYear > MAX_BARS_PER_YEAR) problems.stop(null, "bars-too-close", { number: MAX_BARS_PER_YEAR });
  return { bars, barsPerYear, findings: [...findings, ...inspect(bars)] };
}

function checkRow({ line, open, high, low, close, volume }: Columns, i: number, problems: Problems): void {
  const own = line[i]!;
  if (!isPrice(close[i]!)) problems.add(own, "price-out-of-range", { column: "close" });
  for (const [column, value] of [["open", open[i]!], ["high", high[i]!], ["low", low[i]!]] as const)
    if (!Number.isNaN(value) && !isPrice(value)) problems.add(own, "price-out-of-range", { column });
  if (volume[i]! < 0 || volume[i]! > MAX) problems.add(own, "volume-out-of-range", { column: "volume" });
  // Comparisons with NaN are false, so an unknown value breaks no rule.
  const [o, h, l, c] = [open[i]!, high[i]!, low[i]!, close[i]!];
  if (l > h || o > h || c > h || o < l || c < l) problems.add(own, "not-between-low-and-high");
}

/** List missing bars and price jumps, in the order of time. Nothing is changed or filled. */
function inspect({ time, close }: Bars): Finding[] {
  const n = time.length;
  const steps = new Map<number, number>();
  for (let i = 1; i < n; i++) {
    const step = time[i]! - time[i - 1]!;
    steps.set(step, (steps.get(step) ?? 0) + 1);
  }
  const [step] = [...steps].reduce((a, b) => (b[1] > a[1] || (b[1] === a[1] && b[0] < a[0]) ? b : a));
  const days = time.map((moment) => Math.floor(moment / DAY));
  // Day 0 was a Thursday, so days 2 and 3 of each seven are a weekend.
  const weekday = (day: number): number => (((day + 3) % 7) + 7) % 7;
  const workdays = step === DAY && days.every((day) => weekday(day) < 5);
  const limit = workdays ? 4 * DAY : step;
  // Workdays before a day, counted from a Monday.
  const before = (day: number): number => Math.floor((day + 3) / 7) * 5 + Math.min(weekday(day), 5);
  const found: Finding[] = [];
  const moves = new Float64Array(n - 1);
  for (let i = 1; i < n; i++) {
    moves[i - 1] = Math.abs(Math.log(close[i]!) - Math.log(close[i - 1]!));
    const distance = time[i]! - time[i - 1]!;
    if (distance > limit) found.push({ kind: "missing-bars", time: time[i - 1]!, number: distance / step });
    else if (workdays) {
      const missing = before(days[i]!) - before(days[i - 1]!) - 1;
      if (missing > 0) found.push({ kind: "missing-days", time: time[i - 1]!, number: missing });
    }
  }
  const moving = moves.filter((move) => move > 0).sort();
  if (moving.length) {
    const half = moving.length / 2;
    const median = (moving[Math.ceil(half) - 1]! + moving[Math.floor(half)]!) / 2;
    moves.forEach((move, i) => {
      if (move / median > JUMP)
        found.push({ kind: "price-jump", time: time[i + 1]!, number: move / median });
    });
  }
  return found.sort((a, b) => a.time - b.time);
}
