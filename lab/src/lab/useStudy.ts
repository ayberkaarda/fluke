import type { LuckResult, Rule, RunOfRule } from "../engine/api.ts";
import { type Asked, useAsk } from "./context.tsx";
import type { Desk, LabError, Place } from "./lab.ts";
import { brightest, check, type Checked, luckOf, open, type Opened } from "./questions.ts";
import { honest, nameOf } from "./rules.ts";

export interface Question {
  /** The study in which the rules were searched. */
  readonly desk: Desk;
  /** The study that counts the same rules without the built-in mistake. Often the same one. */
  readonly honestDesk: Desk;
  readonly tried: readonly Rule[];
  /** The rule in question, or null for the brightest of all that were tried. */
  readonly rule: Rule | null;
  /** 0 is the raw curve, 1 to 4 are the corrections, 5 is the verdict. */
  readonly step: number;
  /** Look for look-ahead before it is asked for, so that the first step opens at once. */
  readonly ahead: boolean;
  /** Milliseconds to wait before luck is computed anew, for sliders. */
  readonly delay?: number;
}

export interface StudyView {
  readonly runs: readonly RunOfRule[];
  readonly run: RunOfRule;
  readonly checked: Checked | null;
  readonly opened: Opened | null;
  readonly single: LuckResult | null;
  readonly many: LuckResult | null;
  readonly fresh: LuckResult | null;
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
const placeName = (place: Place) => (place.kind === "made" ? JSON.stringify(place.world) : `file ${String(place.id)}`);

export function useLuck(
  place: Place,
  rules: readonly Rule[] | null,
  period: "search" | "final",
  settings: { readonly keepOld?: boolean; readonly delay?: number } = {},
): Asked<LuckResult> {
  const name = rules === null ? null : `luck ${placeName(place)} ${period} ${names(rules)}`;
  return useAsk(name, (lab, options) => lab.keep(name ?? "", () => luckOf(lab, place, rules ?? [], period, options)), settings);
}

export function useStudy({ desk, honestDesk, tried, rule, step, ahead, delay = 0 }: Question): Studied {
  const all = tried.length === 0 ? null : tried;
  const wanted = rule === null ? "" : nameOf(rule);
  // The rule and its result stay together, so that the old one is shown until the new one is there.
  const searched = useAsk(
    all === null ? null : `runs ${desk.study} ${wanted} of ${names(tried)}`,
    async (lab, options) => {
      const results = await lab.results(desk, tried, options);
      return { runs: results, run: rule === null ? brightest(results) : results.find((one) => nameOf(one.rule) === wanted) };
    },
    { keepOld: true },
  );
  const { runs, run } = searched.value ?? { runs: null, run: undefined };
  const settled = searched.current && run !== undefined;
  const mine = run === undefined ? "" : nameOf(run.rule);

  const checked = useAsk(
    settled && (ahead || step > 0) ? `check ${desk.study} ${mine}` : null,
    (lab, options) => {
      if (run === undefined) throw new Error("There is no rule to check");
      return check(lab, desk, honestDesk, run.rule, options);
    },
  );
  const opened = useAsk(
    settled && checked.current && step > 3 ? `open ${honestDesk.study} ${mine} ${names(tried)}` : null,
    (lab, options) => {
      if (run === undefined) throw new Error("There is no rule to judge");
      return open(lab, honestDesk, run.rule, tried, options);
    },
  );
  const first = tried[0];
  const single = useLuck(desk.place, first === undefined ? null : [first], "search", { keepOld: true });
  const many = useLuck(desk.place, all, "search", { keepOld: true, delay });
  const fresh = useLuck(
    desk.place,
    run !== undefined && opened.current && opened.value?.fresh != null ? [honest(run.rule)] : null,
    "final",
  );

  const asked = [searched, checked, opened, single, many, fresh];
  const error = asked.find((one) => one.error !== null)?.error ?? null;
  const slow = asked.some((one) => one.slow);
  const progress = many.current ? null : many.progress;
  const growing = progress?.stage === "luck" ? progress.done : null;
  if (runs === null || run === undefined) return { view: null, error, slow, growing };

  let ready = 0;
  if (checked.value !== null && checked.current) {
    ready = many.current && single.current ? 3 : 2;
    if (ready === 3 && opened.value !== null && opened.current && (opened.value.fresh === null || fresh.current)) ready = 5;
  }
  return {
    view: {
      runs,
      run,
      checked: checked.value,
      opened: opened.value,
      single: single.value,
      many: many.value,
      fresh: fresh.value,
      step: Math.min(step, ready),
    },
    error,
    slow,
    growing,
  };
}
