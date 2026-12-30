import type { ForecastResult } from "./api.ts";
import { Forecast } from "./report.ts";

/** Read the published file. One that is of another version is refused as a whole. */
export function readForecast(text: string): ForecastResult {
  let given: unknown;
  try {
    given = JSON.parse(text);
  } catch {
    return { kind: "unreadable" };
  }
  const found = Forecast.safeParse(given);
  if (!found.success) return { kind: "unreadable" };
  const { always_up: alwaysUp, ...rest } = found.data;
  return { kind: "forecast", data: { ...rest, alwaysUp } };
}
