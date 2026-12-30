import { useWords, type Words } from "../lab/context.tsx";
import { above, isSplit, total } from "../lab/questions.ts";
import type { StudyView } from "../lab/useStudy.ts";

export const STEPS = [1, 2, 3, 4, 5] as const;
const NAMES = ["rail.1", "rail.2", "rail.3", "rail.4", "rail.5"] as const;

/** What each step says once it was reached. A step that was not reached says "not yet". */
export function railValues(view: StudyView, words: Words): readonly string[] {
  const { t, pct, num } = words;
  const { step, checked, opened, run, single, many } = view;
  const swap = (a: string, b: string) => `${a} \u2192 ${b}`;
  const later = t("rail.notYet");
  if (checked === null || step === 0) return STEPS.map(() => later);
  const paid = total(checked.paid);
  const known = pct(total(checked.known));
  const verdict = opened?.verdict;
  const freshText =
    opened?.fresh == null ? t("rail.none") : swap(pct(paid), pct(total(opened.fresh)));
  const values = [
    checked.leak === null ? t("rail.noneFound") : swap(pct(total(run.gross)), known),
    swap(known, pct(paid)),
    single === null || many === null
      ? later
      : t("rail.tries", {
          a: num(above(single.luck.best, paid)),
          b: num(above(many.luck.best, paid)),
        }),
    opened?.fresh != null && !opened.isNew ? t("rail.again", { x: freshText }) : freshText,
    verdict === undefined || verdict.kind === "no-verdict"
      ? t("rail.none")
      : isSplit(verdict)
        ? t("rail.disagree")
        : t(verdict.conclusion === "consistent with luck" ? "rail.enough" : "rail.notEnough"),
  ];
  return values.map((value, i) => (i < step ? value : later));
}

interface Props {
  readonly values: readonly string[];
  /** The step that is shown, from 1, or 0 for none. */
  readonly current: number;
  /** Null shows the steps without a way to press them. */
  readonly onStep: ((step: number) => void) | null;
}

export function Rail({ values, current, onStep }: Props) {
  const { t } = useWords();
  return (
    <nav className="rail" aria-label={t("corrections")}>
      <div className="wrap">
        <ol>
          {STEPS.map((step, i) => (
            <li key={step}>
              <button
                type="button"
                disabled={onStep === null}
                aria-current={step === current ? "step" : undefined}
                onClick={() => {
                  onStep?.(step);
                }}
              >
                <b>
                  {step < 5 ? `${String(step)}. ` : ""}
                  {t(NAMES[i] ?? "rail.5")}
                </b>
                <span className="swap">{values[i]}</span>
              </button>
            </li>
          ))}
        </ol>
      </div>
    </nav>
  );
}
