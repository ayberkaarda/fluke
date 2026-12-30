import { expect, test } from "vitest";
import { finalCapital, measured, ratesOf } from "./engine.ts";

/** Long while the price falls to 1 % of itself and a fee of 1 % is due. `tests/test_engine.py` asks
 * both engines of the package about the same markets. */
test.each([
  [0, true],
  [9e-18, true],
  [0.9e-6, true],
  [1.1e-6, false],
])("of a capital of 1, %d is left", (left, ruined) => {
  const close = Float64Array.of(100, 1 + 100 * left, 1, 1);
  const returns = Float64Array.from([1, 2, 3], (t) => close[t]! / close[t - 1]! - 1);
  const rates = ratesOf({ fee: 0.01, spread: 0, slippage: 0 }, close);
  const signals = Float64Array.of(1, -1, -1, -1);
  const { metrics, net } = measured(signals, returns, rates, 12);
  expect(metrics.ruined).toBe(ruined);
  expect(metrics.totalReturn === -1).toBe(ruined);
  expect(net[0] === -1).toBe(ruined);
  expect(finalCapital(signals, returns, rates, 0) === 0).toBe(ruined);
  // Who was ruined before the new bars begins them with 1 and never trades again.
  expect(finalCapital(signals, returns, rates, 1) === 1).toBe(ruined);
  expect(measured(signals, returns, rates, 12, 1).metrics.ruined).toBe(ruined);
});
