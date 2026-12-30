import { type Dispatch, type SetStateAction, useEffect, useRef, useState } from "react";
import type { MarketInfo } from "../engine/api.ts";
import {
  addMany,
  type Bench,
  checkNow,
  isChecked,
  pick,
  pickFamily,
  setPeek,
  slide,
  untried,
} from "../lab/bench.ts";
import { useAsk, useWords, type Words } from "../lab/context.tsx";
import { above, brightest, changes, dissent, isSplit, middle, total } from "../lab/questions.ts";
import { ALL, type BuiltRule, FAMILIES, nameOf, scales, settings } from "../lab/rules.ts";
import { type StudyView, useStudy } from "../lab/useStudy.ts";
import { luckAt, Pile, RuleCurve, spans, valueAt } from "../parts/Evidence.tsx";
import { Title } from "../parts/Frame.tsx";
import { Rail, railValues, STEPS } from "../parts/Rail.tsx";
import {
  DisagreeView,
  EmptyLow,
  Failure,
  LeakView,
  Loading,
  NoVerdictView,
  PendingView,
  StateView,
} from "../parts/States.tsx";

const MORE = 20;
/** Luck is computed when a slider rests for a moment. The result of the rule itself comes at once. */
const REST = 120;

interface Props {
  readonly bench: Bench;
  readonly onBench: Dispatch<SetStateAction<Bench>>;
  /** Change between the made-up market and the own prices, if there are any. */
  readonly onSwitch: (() => void) | null;
}

export function BuildPage({ bench, onBench, onSwitch }: Props) {
  const words = useWords();
  const { t, num, pct, rich } = words;
  const [leakOpen, setLeakOpen] = useState(false);
  /** After a search at random the brightest one is shown, as somebody who searches would do. */
  const toBest = useRef(false);
  const { rule, tried, step, place } = bench;
  const desk = { study: bench.study, place };
  const { view, error, slow } = useStudy({ desk, honestDesk: desk, tried, rule, step, ahead: false, delay: REST });
  const info = useAsk(`market ${bench.study}`, (lab, options) => lab.market(place, options));
  const truth = useAsk(step === 5 && place.kind === "made" ? `truth ${bench.study}` : null, async (lab) =>
    (await lab.engine()).truth((await lab.market(place)).id),
  );
  const best = view === null ? undefined : brightest(view.runs);
  const complete = view !== null && view.runs.length === tried.length;

  useEffect(() => {
    if (!toBest.current || !complete || best === undefined) return;
    toBest.current = false;
    onBench((old) => pick(old, best.rule as BuiltRule));
  }, [complete, best, onBench]);

  if (error !== null) return <Failure error={error} step={step} tries={tried.length} />;

  const kinds = (
    <div className="fam" role="group" aria-label={t("build.kind")}>
      {FAMILIES.map((family) => (
        <button
          key={family}
          type="button"
          className="btn"
          aria-pressed={rule?.family === family}
          onClick={() => {
            onBench((old) => pickFamily(old, family));
          }}
        >
          {t(`build.${family}`)}
        </button>
      ))}
    </div>
  );
  if (rule === null)
    return (
      <StateView
        title={t("state.empty")}
        acts={kinds}
        rail={<Rail values={STEPS.map(() => t("rail.notYet"))} current={0} onStep={null} />}
        low={<EmptyLow />}
      >
        <p>{t("state.emptyText")}</p>
      </StateView>
    );
  if (view === null) return <Loading slow={slow} />;

  /** The rail may be pressed anywhere, but nothing goes past the check for look-ahead. */
  const to = (next: number) => {
    setLeakOpen(false);
    onBench((old) => (next === 1 || (next > 1 && isChecked(old)) ? checkNow(old, next) : { ...old, step: next }));
  };
  if (step > 0 && !isChecked(bench))
    return (
      <PendingView
        onStep={to}
        onCheck={() => {
          to(1);
        }}
      />
    );

  const { checked, opened, many, step: shown } = view;
  const tries = tried.length;
  const values = railValues(view, tries, words);
  const verdict = opened?.verdict;
  const back = () => {
    to(0);
  };
  if (leakOpen && checked?.leak != null)
    return (
      <LeakView
        checked={checked}
        leak={checked.leak}
        onStep={to}
        onGo={() => {
          to(1);
        }}
      />
    );
  if (shown === 5 && verdict?.kind === "judgement" && isSplit(verdict) && checked !== null)
    return (
      <DisagreeView
        judgement={verdict}
        paid={total(checked.paid)}
        truth={truth.value}
        values={values}
        onStep={to}
        acts={
          <button type="button" className="btn main" onClick={back}>
            {t("state.backToRule")}
          </button>
        }
      />
    );
  if (shown >= 4 && verdict?.kind === "no-verdict")
    return <NoVerdictView verdict={verdict} values={values} onStep={to} onBack={back} />;

  const market = info.value;
  const name = nameOf(rule);
  const isBest = best !== undefined && nameOf(best.rule) === name;
  const own = place.kind === "own";
  const luck = luckAt(view, true);
  const half = many === null ? null : pct(middle(many.best));
  const [head, sub] = sentences(view, { tries, isBest, own, market }, words);
  const waiting = shown < step;
  const truthButton = (
    <button
      type="button"
      className="btn main"
      onClick={() => {
        if (!waiting) to(step < 5 ? step + 1 : 0);
      }}
    >
      {t(step === 0 ? "do.show" : step < 5 ? "do.next" : "build.restart")}
    </button>
  );
  return (
    <div className="build" aria-busy={waiting}>
      <div className="wrap two">
        <div className="set">
          <div className="o o3">
            <Title>{t("build.title")}</Title>
            {!own && <p className="where">{t("picked.build")}</p>}
            {onSwitch !== null && (
              <p className="where">
                {own && <span>{t("build.onOwn", { name: place.name })} </span>}
                <button type="button" className="linklike" onClick={onSwitch}>
                  {t(own ? "build.toMade" : "build.toOwn")}
                </button>
              </p>
            )}
          </div>
          <div className="o o4">
            {kinds}
            <p className="explain">{t(`build.${rule.family}.text`)}</p>
            <Sliders rule={rule} onBench={onBench} />
            <label className="peek">
              <input
                type="checkbox"
                checked={rule.peek === true}
                onChange={(event) => {
                  const { checked: peek } = event.target;
                  onBench((old) => setPeek(old, peek));
                }}
              />
              <span>
                {t("build.peek")}
                <small>{t("build.peekText")}</small>
              </span>
            </label>
          </div>
          <div className="tally o o5">
            <p className="n" aria-live="polite">
              <b>{num(tries)}</b>
              <span>{t(tries === 1 ? "build.triedOne" : "build.tried")}</span>
            </p>
            <div className="dots" aria-hidden="true">
              {tried.map((one) => (
                <i key={nameOf(one)} className={nameOf(one) === name ? "me" : ""} />
              ))}
            </div>
            <p className="lesson">
              {half !== null &&
                many !== null &&
                (tries === 1
                  ? rich("build.lessonOne", { p: half })
                  : rich("build.lesson", { n: num(tries), p: half }))}
            </p>
            <div className="acts">
              <button
                type="button"
                className="btn"
                disabled={tries >= ALL.length * 2 || untried(bench, 1).length === 0}
                onClick={() => {
                  toBest.current = true;
                  const rules = untried(bench, MORE);
                  onBench((old) => addMany(old, rules));
                }}
              >
                {t(untried(bench, 1).length === 0 ? "build.all" : "build.more")}
              </button>
              {best !== undefined && !isBest && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    onBench((old) => pick(old, best.rule as BuiltRule));
                  }}
                >
                  {rich("build.best", { p: pct(total(best.gross)) })}
                </button>
              )}
            </div>
          </div>
        </div>
        <div className="right">
          <div className="top o o1">
            <div aria-live="polite">
              <h2>{head}</h2>
              <p>{sub}</p>
              {shown === 1 && checked?.leak != null && (
                <button
                  type="button"
                  className="linklike"
                  onClick={() => {
                    setLeakOpen(true);
                  }}
                >
                  {t("do.leak")}
                </button>
              )}
            </div>
            <div className="beside">{truthButton}</div>
          </div>
          <div className="o o2">
            <RuleCurve view={view} market={market} time={350} />
          </div>
          <div className="o o6">{truthButton}</div>
          <Rail values={values} current={shown} onStep={to} />
          <div className="o o8">
            <div className="pileh">
              <p>
                {shown === 4
                  ? t("build.luckFresh")
                  : tries === 1
                    ? t("build.luckOne")
                    : t("build.luck", { n: num(tries) })}
              </p>
              <span>{t(own ? "build.dotsOwn" : "build.dots")}</span>
            </div>
            <Pile luck={luck} value={valueAt(view)} />
          </div>
        </div>
      </div>
    </div>
  );
}

function Sliders({ rule, onBench }: { readonly rule: BuiltRule; readonly onBench: Props["onBench"] }) {
  const { t, num, dec } = useWords();
  const [first, second] = scales(rule.family);
  const [a, b] = settings(rule);
  const days = (value: number) => t("build.days", { n: num(value) });
  const far = (value: number) => t("build.deviations", { n: dec(value, 1) });
  const crossing = rule.family === "crossings";
  const sliders = [
    {
      name: t(crossing ? "build.short" : rule.family === "band-reversal" ? "build.average" : "build.back"),
      values: first,
      value: a,
      say: days,
    },
    ...(second === null
      ? []
      : [{ name: t(crossing ? "build.long" : "build.width"), values: second, value: b, say: crossing ? days : far }]),
  ];
  return sliders.map(({ name, values, value, say }, i) => (
    <label key={i} className="sl">
      <span>
        {name}
        <b className="num">{say(value)}</b>
      </span>
      <input
        type="range"
        min={0}
        max={values.length - 1}
        step={1}
        value={values.indexOf(value)}
        aria-valuetext={say(value)}
        onChange={(event) => {
          const index = Number(event.target.value);
          onBench((old) => slide(old, i === 0 ? 0 : 1, index));
        }}
      />
    </label>
  ));
}

interface About {
  readonly tries: number;
  readonly isBest: boolean;
  readonly own: boolean;
  readonly market: MarketInfo | null;
}

function sentences(view: StudyView, { tries, isBest, own, market }: About, words: Words) {
  const { t, rich, pct, num } = words;
  const { step, run, checked, opened, many } = view;
  const raw = total(run.gross);
  if (step === 0 || checked === null)
    return [
      rich(own ? "build.0.own" : "build.0", { p: pct(raw) }),
      tries > 1 && isBest ? t("build.0.best", { n: num(tries) }) : t("build.0.text"),
    ];
  const paid = total(checked.paid);
  const k = num(above(many?.best ?? [], paid));
  if (step === 1)
    return checked.leak === null
      ? [t("build.1.clean"), t("build.1.cleanText")]
      : [t("build.1.leak"), rich("build.1.leakText", { p: pct(raw), q: pct(total(checked.known)) })];
  if (step === 2)
    return [
      rich("build.2", { p: pct(paid) }),
      t("rule.2.text", { n: num(changes(checked.known, checked.market.searchCloses)) }),
    ];
  if (step === 3)
    return [tries === 1 ? t("build.3.one") : t("build.3", { n: num(tries) }), t("build.3.text", { k })];
  if (step === 4)
    return [
      rich("build.4", { p: opened?.fresh == null ? "\u2013" : pct(total(opened.fresh)) }),
      own ? t("build.4.own", { span: spans(market, words)[1] }) : t("build.4.text"),
    ];
  const verdict = opened?.verdict;
  const luck = verdict?.kind !== "judgement" || verdict.conclusion === "consistent with luck";
  const apart = verdict?.kind === "judgement" ? dissent(verdict) : null;
  return [
    t(luck ? "build.5.luck" : "build.5.beyond"),
    <>
      {tries === 1 ? rich("build.5.one", { p: pct(paid), k }) : rich("build.5.text", { p: pct(paid), n: num(tries), k })}
      {apart !== null && ` ${t(`verdict.apart.${apart}`)}`}
    </>,
  ];
}
