import type { HonestRule, LuckResult, Rule, RunOfRule } from "../engine/api.ts";
import { type Asked, useAsk } from "./context.tsx";
import { type Desk, type LabError, type Place, placeName } from "./lab.ts";
import { brightest, check, type Checked, FREE, luckOf, open, type Opened } from "./questions.ts";
import { distinct, honest, nameOf } from "./rules.ts";

export interface Question {
  readonly desk: Desk;
  readonly tried: readonly Rule[];
  /** The rules that the verdict chooses from. */
  readonly judged: readonly HonestRule[];
  /** The rule in question, or null for the brightest of all that were tried. */
  readonly rule: Rule | null;
  /**
   * 0 is the raw curve, 1 to 4 are the corrections, 5 is the verdict. From 1 on the rule is checked,
   * and from 4 on the new data are opened. So a step is only passed on when it was asked for.
   */
  readonly step: number;
  /** Look for look-ahead before it is asked for, so that the first step opens at once. */
  readonly ahead: boolean;
  /** Compare the raw curve with all settings that were tried, and not with a single one. */
  readonly wide: boolean;
  /** Milliseconds to wait before luck is computed anew, for sliders. */
  readonly delay?: number;
}

/** A picture of luck, and how many settings were tried in each of its markets. */
export interface Pictured {
  readonly luck: LuckResult;
  readonly settings: number;
  /** Whether it is about the settings of now. */
  readonly current: boolean;
}

export interface StudyView {
  readonly runs: readonly RunOfRule[];
  /** The rule on the page. From the opening of the new data on it is the one of the verdict. */
  readonly run: RunOfRule;
  /** The rule that was asked for. */
  readonly asked: Rule;
  /** Whether `run` belongs to the current settings. */
  readonly current: boolean;
  /** Whether the verdict is about another rule than the one that was asked for. */
  readonly other: boolean;
  readonly checked: Checked | null;
  readonly opened: Opened | null;
  /** Tries that the engine counts, or null while it is asked. */
  readonly trials: number | null;
  /** Luck without costs, for the curve before the costs. */
  readonly free: Pictured | null;
  readonly single: Pictured | null;
  readonly many: Pictured | null;
  readonly fresh: Pictured | null;
  /** The last step whose results are all there. It is `step` as soon as everything has arrived. */
  readonly step: number;
}

export interface Studied {
  readonly view: StudyView | null;
  readonly error: LabError | null;
  readonly slow: boolean;
  /** Markets of luck that are ready, while they are made for the first time. */
  readonly growing: number | null;
}

const names = (rules: readonly Rule[]) => rules.map(nameOf).join();

interface LuckSettings {
  readonly keepOld?: boolean;
  readonly delay?: number;
  readonly free?: boolean;
}

export function useLuck(
  place: Place,
  rules: readonly Rule[] | null,
  period: "search" | "final",
  { free = false, ...settings }: LuckSettings = {},
): Asked<Pictured> {
  const name =
    rules === null
      ? null
      : `luck ${placeName(place)} ${period} ${free ? "free " : ""}${names(rules.map(honest))}`;
  const asked = useAsk(
    name,
    async (lab, options) => {
      const wanted = distinct((rules ?? []).map(honest));
      const luck = await lab.keep(
        name ?? "",
        (_, own) => luckOf(lab, place, wanted, period, own, free ? FREE : undefined),
        options,
      );
      return { luck, settings: wanted.length };
    },
    settings,
  );
  return {
    ...asked,
    value: asked.value === null ? null : { ...asked.value, current: asked.current },
  };
}

export function useStudy({ desk, tried, judged, rule, step, ahead, wide, delay = 0 }: Question): Studied {
  const all = tried.length === 0 ? null : tried;
  const wanted = rule === null ? "" : nameOf(rule);
  // The rule and its result stay together, so that the old one is shown until the new one is there.
  const searched = useAsk(
    all === null ? null : `runs ${desk.study} ${wanted} of ${names(tried)}`,
    async (lab, options) => {
      const runs = await lab.results(desk, tried, options);
      const chosen = rule ?? brightest(runs)?.rule;
      if (chosen === undefined) throw new Error("There is no rule to show");
      return {
        runs,
        run: await lab.result(desk, chosen, options),
        trials: await lab.count(desk, options),
      };
    },
    { keepOld: true },
  );
  const asked = searched.value?.run;
  const settled = searched.current && asked !== undefined;
  const mine = asked === undefined ? "" : nameOf(asked.rule);

  const checked = useAsk(
    settled && (ahead || step > 0) ? `check ${desk.study} ${mine} ${names(judged)}` : null,
    (lab, options) => {
      if (asked === undefined) throw new Error("There is no rule to check");
      return check(lab, desk, asked.rule, judged, options);
    },
  );
  const opened = useAsk(
    settled && checked.current && step > 3 ? `open ${desk.study} ${names(judged)} of ${names(tried)}` : null,
    (lab, options) => open(lab, desk, judged, options),
  );
  const first = tried.slice(0, 1);
  const paid = ahead || step > 1;
  const free = useLuck(desk.place, all === null || step > 1 ? null : wide ? all : first, "search", {
    keepOld: true,
    delay,
    free: true,
  });
  const single = useLuck(desk.place, all === null || !paid ? null : first, "search", { keepOld: true });
  const many = useLuck(desk.place, paid ? all : null, "search", {
    keepOld: true,
    delay,
  });
  const fresh = useLuck(
    desk.place,
    opened.current && opened.value?.fresh != null && opened.value.rule !== null ? [opened.value.rule] : null,
    "final",
  );

  const parts = [searched, checked, opened, free, single, many, fresh];
  const error = parts.find((one) => one.error !== null)?.error ?? null;
  const slow = parts.some((one) => one.slow);
  const progress = many.current ? null : many.progress;
  const growing = progress?.stage === "luck" ? progress.done : null;
  if (searched.value === null || asked === undefined) return { view: null, error, slow, growing };

  let ready = 0;
  if (checked.value !== null && checked.current) {
    ready = many.current && single.current ? 3 : 2;
    if (ready === 3 && opened.value !== null && opened.current && (opened.value.fresh === null || fresh.current)) ready = 5;
  }
  const shown = Math.min(step, ready);
  const judgedRule = shown > 3 ? (opened.value?.rule ?? null) : null;
  const other = judgedRule !== null && nameOf(judgedRule) !== nameOf(honest(asked.rule));
  const change =
    other && opened.value?.claimed != null && opened.value.paid !== null && checked.value !== null
      ? {
          run: {
            rule: judgedRule,
            gross: opened.value.claimed,
            net: opened.value.paid,
            seenBefore: true,
          },
          checked: {
            ...checked.value,
            known: opened.value.claimed,
            paid: opened.value.paid,
            leak: null,
          },
        }
      : null;
  return {
    view: {
      runs: searched.value.runs,
      run: change?.run ?? asked,
      asked: asked.rule,
      current: settled,
      other: change !== null,
      checked: change?.checked ?? checked.value,
      opened: opened.value,
      trials: checked.value?.trials ?? (settled ? searched.value.trials : null),
      free: free.value,
      single: single.value,
      many: many.value,
      fresh: fresh.value,
      step: shown,
    },
    error,
    slow,
    growing,
  };
}
