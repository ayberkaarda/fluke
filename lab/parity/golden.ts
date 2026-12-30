/** The shape of the files in `golden`, which `studies/golden.py` writes. */
import type { Costs, HonestRule, Metrics, Rule, World } from "../src/engine/api.ts";
import type { Recipe } from "./recipe.ts";

type Row = readonly number[];

export interface Golden {
  readonly random: readonly {
    readonly seeds: Row;
    readonly uniform: Row;
    readonly child: Row;
    readonly below: Row;
    readonly mixed: Row;
    readonly normal: Row;
    readonly student: Row;
    readonly shuffled: Row;
    readonly spread: Readonly<Record<string, readonly Row[]>>;
  }[];
  readonly distributions: {
    readonly normal: readonly (readonly [number, number])[];
    readonly quantile: readonly (readonly [number, number])[];
    readonly student: readonly (readonly [number, number, number])[];
  };
  readonly markets: readonly {
    readonly world: World;
    readonly close: Row;
    readonly volume: Row;
    readonly firstTime: number;
    readonly lastTime: number;
    readonly shuffled: Row;
  }[];
  readonly runs: readonly {
    readonly market: number;
    readonly rules: readonly Rule[];
    readonly costs: Costs;
    readonly rates: Row;
    readonly trials: readonly string[];
    readonly metrics: readonly Metrics[];
    readonly firstSums: Row;
    readonly deviations: Row;
  }[];
  readonly positions: readonly {
    readonly seed: number;
    readonly scale: number;
    readonly jump: boolean;
    readonly net: Row;
    readonly metrics: Metrics;
    readonly sums: Row;
  }[];
  readonly statistics: readonly {
    readonly market: number;
    readonly rules: readonly Rule[];
    readonly costs: Costs;
    readonly seed: number;
    readonly records: readonly {
      readonly blockLength: number;
      readonly groupCount: number;
      readonly sums: Row;
      readonly sharpe?: number;
      readonly skew?: number;
      readonly kurtosis?: number;
      readonly groups?: number;
      readonly groupError?: number;
      readonly above?: number;
      readonly reach?: number;
    }[];
    readonly effectiveTrials: number;
    readonly expectedMaximum: number;
    readonly deflated: number;
    readonly reality: number;
    readonly overfitting: number;
  }[];
  readonly leaks: readonly { readonly market: number; readonly rules: readonly Rule[]; readonly report: object }[];
  readonly finals: readonly {
    readonly market: number;
    readonly rule: HonestRule;
    readonly costs: Costs;
    readonly returns: Row;
    readonly value: number;
  }[];
  readonly studies: readonly { readonly name: string; readonly audits: readonly GoldenAudit[] }[];
  readonly "random-studies": readonly {
    readonly markets: readonly (World | Recipe)[];
    readonly audits: readonly {
      readonly market: number;
      readonly rules: readonly Rule[];
      readonly costs: Costs;
      readonly openFinal: boolean;
      readonly answer: ShortAnswer;
    }[];
  }[];
  readonly files: readonly {
    readonly name: string;
    readonly text: string;
    readonly times?: Row;
    readonly closes?: Row;
    readonly findings?: readonly (readonly [string, number])[];
    readonly wrongLines?: Row;
  }[];
}

export interface GoldenAudit {
  readonly world: World;
  readonly rules: readonly Rule[];
  readonly costs: Costs;
  readonly openFinal: boolean;
  readonly answer: { readonly verdict: GoldenVerdict; readonly trials: number };
}

export interface ShortAnswer {
  readonly trials: number;
  readonly reason?: string;
  readonly conclusion?: string;
  readonly variant?: number;
  readonly methods?: readonly (readonly [string, number])[];
  /** What each step leaves, as an annual Sharpe ratio. */
  readonly after: readonly (number | null)[];
  readonly effectiveTrials?: number;
  /** The share of the new data that was known, and how often some were opened before. */
  readonly final?: readonly [number | null, number | null];
}

export interface GoldenVerdict {
  readonly kind: string;
  readonly steps: readonly object[];
  readonly methods?: readonly { readonly name: string; readonly value: number }[];
  readonly effectiveTrials?: number;
  readonly finalKnown?: number | null;
  readonly finalEarlier?: number | null;
}
