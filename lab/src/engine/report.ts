// Made by `uv run python -m studies.lab_types` from src/fluke/report.py. Do not edit it.
import * as z from "zod/mini";

export const Count = z.int().check(z.gte(0));
export type Count = z.infer<typeof Count>;

export const Share = z.number().check(z.gte(0), z.lte(1));
export type Share = z.infer<typeof Share>;

export const Range = z.strictObject({
  promised: Share,
  low: z.number(),
  high: z.number(),
});
export type Range = z.infer<typeof Range>;

export const Rise = z.strictObject({
  low: Share,
  high: Share,
});
export type Rise = z.infer<typeof Rise>;

export const Period = z.strictObject({
  result: z.number(),
  ranges: z.array(Range),
  rise: Rise,
  opinion: z.enum(["up", "down", "none"]),
});
export type Period = z.infer<typeof Period>;

export const Coverage = z.strictObject({
  regime: z.enum(["all", "calm", "usual", "stormy"]),
  promised: Share,
  kept: Count,
  periods: Count,
});
export type Coverage = z.infer<typeof Coverage>;

export const Answers = z.strictObject({
  answered: Count,
  right: Count,
});
export type Answers = z.infer<typeof Answers>;

export const Forecast = z.strictObject({
  version: z.literal(1),
  unit: z.enum(["day", "week", "month"]),
  first: Count,
  periods: z.array(Period),
  coverage: z.array(Coverage),
  abstention: z.array(Answers),
  always_up: Answers,
  opinions: Answers,
  learned: Count,
  commit: z.string(),
  seed: Count,
});
export type Forecast = z.infer<typeof Forecast>;

export const AboutMarket = z.strictObject({
  name: z.string(),
  synthetic: z.boolean(),
  bars: Count,
  first: z.string(),
  last: z.string(),
  bars_per_year: z.number(),
});
export type AboutMarket = z.infer<typeof AboutMarket>;

export const Conclusion = z.enum(["consistent with luck", "not explained by luck alone"]);
export type Conclusion = z.infer<typeof Conclusion>;

export const MethodName = z.enum(["reality check", "deflated Sharpe ratio", "probability of overfitting", "new data"]);
export type MethodName = z.infer<typeof MethodName>;

export const Method = z.strictObject({
  name: MethodName,
  value: z.number(),
  threshold: z.number(),
  against_luck: z.boolean(),
  decides: z.boolean(),
});
export type Method = z.infer<typeof Method>;

export const StepName = z.enum(["look-ahead", "costs", "number of trials", "new data"]);
export type StepName = z.infer<typeof StepName>;

export const Estimate = z.strictObject({
  value: z.number(),
  low: z.number(),
  high: z.number(),
});
export type Estimate = z.infer<typeof Estimate>;

export const Step = z.strictObject({
  name: StepName,
  before: Estimate,
  after: z.union([Estimate, z.null()]),
  says: z.string(),
});
export type Step = z.infer<typeof Step>;

export const Fraction = z.number().check(z.gte(0), z.lte(0.5));
export type Fraction = z.infer<typeof Fraction>;

export const CostModel = z.strictObject({
  fee: Fraction,
  spread: Fraction,
  slippage: z.number().check(z.gte(0), z.lte(10)),
});
export type CostModel = z.infer<typeof CostModel>;

export const Judgement = z.strictObject({
  kind: z.literal("judgement"),
  conclusion: Conclusion,
  methods: z.array(Method),
  disagreement: z.boolean(),
  steps: z.array(Step),
  strategy: z.string(),
  variant: z.int(),
  market: z.string(),
  returns: z.int(),
  costs: CostModel,
  trials: z.int(),
  effective_trials: z.number(),
  final_opened: z.union([z.string(), z.null()]),
  final_openings_before: z.union([z.int(), z.null()]),
  final_known: z.union([z.number(), z.null()]),
});
export type Judgement = z.infer<typeof Judgement>;

export const Reason = z.enum(["not checked for look-ahead", "cannot be checked for look-ahead", "uses bars that were not known yet", "gives other signals each time", "without costs", "trials are missing in the ledger", "too few bars", "there is no result that could be judged"]);
export type Reason = z.infer<typeof Reason>;

export const NoVerdict = z.strictObject({
  kind: z.literal("no-verdict"),
  reason: Reason,
  detail: z.string(),
  steps: z.array(Step),
});
export type NoVerdict = z.infer<typeof NoVerdict>;

export const Provenance = z.strictObject({
  commit: z.union([z.string(), z.null()]),
  modified: z.boolean(),
  system: z.string(),
  processor: z.string(),
  logical_processors: z.int(),
  python: z.string(),
  packages: z.record(z.string(), z.string()),
});
export type Provenance = z.infer<typeof Provenance>;

export const Report = z.strictObject({
  version: z.literal(1),
  market: AboutMarket,
  verdict: z.union([Judgement, NoVerdict]),
  seed: Count,
  origin: Provenance,
});
export type Report = z.infer<typeof Report>;
