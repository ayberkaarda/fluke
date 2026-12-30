// @vitest-environment node
import { expect, test } from "vitest";
import type { Judgement as OwnJudgement, NoVerdict as OwnNoVerdict } from "./api.ts";
import { type Reading, readTable, shown, timeOf } from "./csv.ts";
import { readForecast } from "./forecast.ts";
import { Pulse } from "./pulse.ts";
import { Conclusion, MethodName, Reason, Report, StepName } from "./report.ts";

const read = (text: string | Uint8Array): Promise<Reading> =>
  readTable(typeof text === "string" ? new TextEncoder().encode(text) : text, new Pulse());
const problems = async (text: string | Uint8Array) => {
  const found = await read(text);
  return found.kind === "refused" ? found.problems : [];
};

test("all problems of a file are listed at once, whatever kind they are", async () => {
  const text = "date,close,high\n2024-01-01,1,2\n2024-01-02,x,2\n2024-01-03,3,2\noops,1,2\n2024-01-05,1\n2024-01-04,1,2\n2024-01-03,1,2\n";
  expect((await problems(text)).map(({ line, code }) => [line, code])).toEqual([
    [3, "not-a-number"], [4, "not-between-low-and-high"], [5, "not-a-time"], [6, "wrong-number-of-values"],
    [8, "not-in-the-order-of-time"],
  ]);
});

test("the first twenty are shown and the others counted", async () => {
  const found = await read(`date,close\n${"2024-01-01,x\n".repeat(50)}`);
  expect(found).toMatchObject({ kind: "refused", more: 30 });
  expect(found.kind === "refused" && found.problems.length).toBe(20);
});

test.each<[string, string | Uint8Array, string, number | null]>([
  ["binary", Uint8Array.of(0x50, 0x4b, 10, 0xff, 0xfe), "not-text", 2],
  ["a zero", "date,close\n2024-01-01,\0", "not-text", 2],
  ["too large", new Uint8Array(20_000_001), "file-too-large", null],
  ["a long line", `date,close\n2024-01-01,1${" ".repeat(4000)}\n`, "line-too-long", 2],
  ["too many rows", `date,close\n${"2024-01-01,1\n".repeat(100_001)}`, "too-many-rows", 100_002],
  ["many columns", `date,close${",x".repeat(63)}\n`, "too-many-columns", 1],
  ["quotes without an end", 'date,close\n"2024-01-01,1\n', "broken-quotes", 2],
  ["bars closer than half a minute", "time,close\n1704067200,1\n1704067201,1\n", "bars-too-close", null],
])("%s is refused", async (_, text, code, line) => {
  expect(await problems(text)).toContainEqual(expect.objectContaining({ code, line }));
});

test("what stands in a file is only shown as short, plain text", async () => {
  expect(shown("a\u0007b\u202e<b>c")).toBe("a\\u{7}b\\u{202e}<b>c");
  const [problem] = await problems(`date,close\n2024-01-01,=HYPERLINK("${"x".repeat(100)}")\n2024-01-02,1\n`);
  expect(problem!.text!.length).toBeLessThanOrEqual(30);
});

test("times that do not exist are none", () => {
  for (const text of ["2023-02-29", "2024-13-01", "2024-01-01T24:00", "2024-01-01T10:60", "0000-01-01", "today", ""])
    expect(timeOf(text), text).toBeNaN();
  expect(timeOf("2024-02-29T23:30:15.25-03:30")).toBe(Date.UTC(2024, 2, 1, 3, 0, 15, 250));
});

const FORECAST = {
  version: 1, unit: "week", first: 700, commit: "abc", seed: 1, always_up: { answered: 10, right: 5 },
  opinions: { answered: 4, right: 3 }, learned: 700,
  periods: [{ result: 0.01, ranges: [{ promised: 0.9, low: -0.1, high: 0.1 }], rise: { low: 0.4, high: 0.6 }, opinion: "none" }],
  coverage: [{ regime: "all", promised: 0.9, kept: 9, periods: 10 }],
  abstention: [{ answered: 5, right: 3 }],
};

test("a published forecast is checked before it is shown", () => {
  expect(readForecast(JSON.stringify(FORECAST))).toMatchObject({ kind: "forecast", data: { alwaysUp: { right: 5 }, learned: 700 } });
  for (const bad of ["", "<html>", "null", JSON.stringify({ ...FORECAST, version: 2 }), JSON.stringify({ ...FORECAST, seed: -1 })])
    expect(readForecast(bad), bad).toEqual({ kind: "unreadable" });
});

test("the words of a verdict are those of the Python report", () => {
  const conclusions: OwnJudgement["conclusion"][] = [...Conclusion.options];
  const methods: OwnJudgement["methods"][number]["name"][] = [...MethodName.options];
  const steps: OwnJudgement["steps"][number]["name"][] = [...StepName.options];
  const own: OwnNoVerdict["reason"][] = [
    "not checked for look-ahead", "uses bars that were not known yet", "without costs",
    "trials are missing in the ledger", "too few bars", "there is no result that could be judged",
  ];
  expect([conclusions.length, methods.length, steps.length]).toEqual([2, 4, 4]);
  for (const reason of own) expect(Reason.options).toContain(reason);
  expect(Report.safeParse({}).success).toBe(false);
});
