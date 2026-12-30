import type { ForecastResult } from "./api.ts";
import { Forecast } from "./report.ts";

/** What a type cannot say. The Python classes check the same. */
function isSound({ periods, coverage, abstention, always_up, opinions }: Forecast): boolean {
  return (
    periods.every(({ ranges, rise }) => [...ranges, rise].every(({ low, high }) => low <= high)) &&
    coverage.every((one) => one.kept <= one.periods) &&
    [...abstention, always_up, opinions].every(({ answered, right }) => right <= answered)
  );
}

/** Read the published file. For a page of this version one of another version is not there. */
export function readForecast(text: string): ForecastResult {
  let given: unknown;
  try {
    given = JSON.parse(text);
  } catch {
    return { kind: "unreadable" };
  }
  const version = typeof given === "object" && given !== null && "version" in given ? given.version : 1;
  if (typeof version === "number" && version !== 1) return { kind: "missing" };
  const found = Forecast.safeParse(given);
  if (!found.success || !isSound(found.data)) return { kind: "unreadable" };
  const { always_up: alwaysUp, ...rest } = found.data;
  return { kind: "forecast", data: { ...rest, alwaysUp } };
}
