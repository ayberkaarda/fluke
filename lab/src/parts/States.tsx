import { type ReactNode, useCallback } from "react";
import { Chart } from "../charts/Chart.tsx";
import { drawFrame } from "../charts/curve.ts";
import type { Stage } from "../charts/stage.ts";
import { type LabError, PATIENCE } from "../lab/lab.ts";
import type { Judgement, NoVerdict, Truth } from "../engine/api.ts";
import { usePage, useWords } from "../lab/context.tsx";
import type { Checked, LeakStory } from "../lab/questions.ts";
import { version } from "../../package.json";
import { unitOf } from "./Evidence.tsx";
import { LinkTo, Title } from "./Frame.tsx";
import { MethodsCard } from "./Methods.tsx";
import { Rail, STEPS } from "./Rail.tsx";

interface Props {
  readonly title: string;
  /** Hidden words keep their place, so that nothing jumps when they appear. */
  readonly quiet?: boolean;
  readonly busy?: boolean;
  readonly children: ReactNode;
  readonly acts: ReactNode;
  /** A card beside the words. Without one there is the empty frame of the chart. */
  readonly card?: ReactNode;
  readonly rail?: ReactNode;
  readonly low?: ReactNode;
}

export function StateView({ title, quiet = false, busy = false, children, acts, card, rail, low }: Props) {
  return (
    <div className="state">
      <div className="sun">
        <section className="wrap stage">
          <div className={quiet ? "say invisible" : "say"}>
            <Title>{title}</Title>
            {children}
            <div className="acts">{acts}</div>
          </div>
          {card ?? <EmptyChart busy={busy} />}
        </section>
      </div>
      {rail}
      <div className="paper">{low === undefined ? <div className="blank" /> : <section className="wrap low">{low}</section>}</div>
    </div>
  );
}

export function EmptyChart({ busy = false }: { readonly busy?: boolean }) {
  const { t, num, pct } = useWords();
  const draw = useCallback(
    (stage: Stage) => {
      const later = t("span.years", { n: num(2) });
      drawFrame(stage, {
        old: t("chart.old", { span: t("span.years", { n: num(3) }) }),
        fresh: t(stage.w < 500 ? "chart.newShort" : "chart.new", { span: later }),
        zero: pct(0),
      });
    },
    [t, num, pct],
  );
  return <Chart draw={draw} label={t("chart.empty")} className="curve" busy={busy} />;
}

export function Note({ title, children }: { readonly title: string; readonly children: ReactNode }) {
  return (
    <div>
      <h2 className="h3">{title}</h2>
      <p>{children}</p>
    </div>
  );
}

const idle = (text: string) => STEPS.map(() => text);

/** Says something only after 400 ms, so that a quick answer does not flash a message. */
export function Loading({ slow, title, text }: { readonly slow: boolean; readonly title?: string; readonly text?: string }) {
  const { t } = useWords();
  return (
    <StateView
      title={title ?? t("state.loading")}
      quiet={!slow}
      busy
      acts={
        <button type="button" className="btn main" disabled>
          {t("do.show")}
        </button>
      }
      rail={<Rail values={idle(t("rail.notYet"))} current={0} onStep={null} />}
    >
      <p role="status">{slow ? (text ?? t("state.loadingText")) : ""}</p>
    </StateView>
  );
}

interface FailureProps {
  readonly error: LabError;
  /** The step at which it stopped, from 0, or null for a place without steps. */
  readonly step: number | null;
  /** How many tries stay counted, or null if none were made by the visitor. */
  readonly tries: number | null;
}

export function Failure({ error, step, tries }: FailureProps) {
  const { t, num } = useWords();
  const { restart } = usePage();
  const at = step === null ? null : Math.max(1, Math.min(5, step));
  const said =
    error.trouble === "worker-timeout"
      ? "state.errorText"
      : error.trouble === "worker-missing"
        ? "state.errorOffline"
        : "state.errorOther";
  return (
    <StateView
      title={t("state.error")}
      acts={
        <>
          <button type="button" className="btn main" onClick={restart}>
            {t("state.retry")}
          </button>
          <button
            type="button"
            className="btn"
            onClick={() => {
              location.reload();
            }}
          >
            {t("state.reload")}
          </button>
        </>
      }
      rail={
        at !== null && (
          <Rail
            values={STEPS.map((one) => t(one === at ? "rail.stopped" : "rail.notYet"))}
            current={at}
            onStep={null}
          />
        )
      }
      low={
        <>
          <Note title={t("state.noHalf")}>{t("state.noHalfText")}</Note>
          <div>
            <h2 className="h3">{t("state.report")}</h2>
            <p className="code" translate="no">
              {error.trouble}
              {error.trouble === "worker-timeout" ? ` ${String(PATIENCE / 1000)} s` : ""}
              {at === null ? "" : `, step ${String(at)} of 5`}, fluke {version}
            </p>
          </div>
        </>
      }
    >
      <p role="alert">
        {t(said)}
        {tries !== null && tries > 0 && ` ${tries === 1 ? t("state.stillOne") : t("state.still", { n: num(tries) })}`}
      </p>
    </StateView>
  );
}

interface LeakProps {
  readonly checked: Checked;
  readonly leak: LeakStory;
  readonly onGo: () => void;
  readonly onStep: (step: number) => void;
}

export function LeakView({ checked, leak, onGo, onStep }: LeakProps) {
  const { t, num } = useWords();
  const day = num(leak.day);
  const unit = unitOf(checked.market);
  const said = (side: number | undefined) =>
    t(side === undefined || side === 0 ? "nothing" : side > 0 ? "up" : "down");
  const last = leak.withFuture.length - 1;
  return (
    <StateView
      title={t("state.leak")}
      acts={
        <button type="button" className="btn main" onClick={onGo}>
          {t("state.leakOn")}
        </button>
      }
      card={<LeakCard leak={leak} unit={unit} />}
      rail={
        <Rail
          values={STEPS.map((step) => (step === 1 ? t(`rail.foundOn${unit}`, { n: day }) : t("rail.notYet")))}
          current={1}
          onStep={onStep}
        />
      }
      low={
        <>
          <Note title={t("state.proves")}>{t("state.provesText")}</Note>
          <Note title={t("state.how")}>{t("state.howText", { n: num(checked.report.places) })}</Note>
        </>
      }
    >
      <p>
        {t(`state.leakSaid${unit}`, {
          n: day,
          a: said(leak.withFuture[last]),
          b: said(leak.without[last]),
        })}
      </p>
      <p>
        <b>{t("state.leakWhy")}</b>
      </p>
    </StateView>
  );
}

function LeakCard({ leak, unit }: { readonly leak: LeakStory; readonly unit: "" | ".bar" }) {
  const { t, num } = useWords();
  const last = leak.withFuture.length - 1;
  const cell = (i: number, base: string) =>
    [base, i < last - 6 ? "wide" : "", i === last ? "hit" : ""].filter((name) => name !== "").join(" ");
  const row = (name: string, sides: readonly number[]) => (
    <tr>
      <th scope="row">{name}</th>
      {sides.map((side, i) => (
        <td key={i} className={cell(i, "")}>
          <Triangle side={side} hit={i === last} />
        </td>
      ))}
    </tr>
  );
  return (
    <div className="card">
      <h2>{t("state.twice")}</h2>
      <table className="sides">
        <thead>
          <tr>
            <th scope="col">{t(`state.day${unit}`)}</th>
            {leak.withFuture.map((_, i) => (
              <th key={i} scope="col" className={cell(i, "")}>
                {num(leak.day - last + i)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {row(t("state.withAll"), leak.withFuture)}
          {row(t(`state.endsOn${unit}`, { n: num(leak.day) }), leak.without)}
        </tbody>
      </table>
      <p>{t("state.triangles")}</p>
    </div>
  );
}

function Triangle({ side, hit }: { readonly side: number; readonly hit: boolean }) {
  const { t } = useWords();
  const name = t(side === 0 ? "nothing" : side > 0 ? "up" : "down");
  return (
    <svg viewBox="0 0 30 30" role="img" aria-label={name} className={hit ? "text-mark" : ""}>
      <path
        fill={side === 0 ? "none" : "currentColor"}
        stroke={side === 0 ? "currentColor" : "none"}
        strokeWidth="3"
        d={side === 0 ? "M6 15h18" : side > 0 ? "M15 5 27 25H3z" : "M15 25 3 5h24z"}
      />
    </svg>
  );
}

interface DisagreeProps {
  readonly judgement: Judgement;
  /** What is left after costs. */
  readonly paid: number;
  readonly truth: Truth | null;
  readonly values: readonly string[];
  readonly onStep: (step: number) => void;
  readonly acts: ReactNode;
  /** Which rule this is about, if it is another one than the chosen one. */
  readonly about: string | null;
}

export function DisagreeView({ judgement, paid, truth, values, onStep, acts, about }: DisagreeProps) {
  const { t, rich, pct, num } = useWords();
  const deciding = judgement.methods.filter((method) => method.decides);
  return (
    <StateView
      title={t("state.disagree")}
      acts={acts}
      card={<MethodsCard judgement={judgement} />}
      rail={<Rail values={values} current={5} onStep={onStep} />}
      low={
        <>
          <Note title={t("state.average")}>{t("state.averageText")}</Note>
          <Note title={t("state.known")}>
            {t(truth === null ? "state.knownOwn" : truth.hasSignal ? "state.knownSignal" : "state.knownNone")}
          </Note>
        </>
      }
    >
      <p>
        {rich("state.disagreeText", {
          p: pct(paid),
          k: num(deciding.filter((method) => method.againstLuck).length),
          n: num(deciding.length),
        })}
      </p>
      <p>
        <b>{t("state.disagreeLuck")}</b>
      </p>
      {about !== null && <p className="fine">{about}</p>}
    </StateView>
  );
}

export function PendingView({ onCheck, onStep }: { readonly onCheck: () => void; readonly onStep: (step: number) => void }) {
  const { t } = useWords();
  return (
    <StateView
      title={t("state.pending")}
      acts={
        <button type="button" className="btn main" onClick={onCheck}>
          {t("state.check")}
        </button>
      }
      rail={
        <Rail
          values={STEPS.map((step) => t(step === 1 ? "rail.unchecked" : "rail.notYet"))}
          current={1}
          onStep={onStep}
        />
      }
      low={
        <>
          <Note title={t("state.long")}>{t("state.longText")}</Note>
          <Note title={t("state.first")}>{t("state.firstText")}</Note>
        </>
      }
    >
      <p>{t("state.pendingText")}</p>
    </StateView>
  );
}

interface NoVerdictProps {
  readonly verdict: NoVerdict;
  readonly values: readonly string[];
  readonly onStep: (step: number) => void;
  readonly onBack: () => void;
}

export function NoVerdictView({ verdict, values, onStep, onBack }: NoVerdictProps) {
  const { t } = useWords();
  return (
    <StateView
      title={t("state.noVerdict")}
      acts={
        <button type="button" className="btn main" onClick={onBack}>
          {t("state.backToRule")}
        </button>
      }
      rail={<Rail values={values} current={5} onStep={onStep} />}
      low={
        <>
          <Note title={t("state.first")}>{t("state.firstText")}</Note>
          <Note title={t("state.canSee")}>{t("state.canSeeText")}</Note>
        </>
      }
    >
      <p>{t(`reason.${verdict.reason}`)}</p>
    </StateView>
  );
}

export function EmptyLow() {
  const { t } = useWords();
  return (
    <>
      <Note title={t("state.zero")}>{t("state.zeroText")}</Note>
      <Note title={t("state.where")}>
        <LinkTo place="rule">{t("state.whereLink")}</LinkTo>
      </Note>
    </>
  );
}
