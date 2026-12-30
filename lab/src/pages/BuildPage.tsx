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
import {
  above,
  brightest,
  candidates,
  changes,
  dissent,
  isSplit,
  middle,
  strongest,
  total,
} from "../lab/questions.ts";
import { ALL, type BuiltRule, FAMILIES, nameOf, scales, settings } from "../lab/rules.ts";
import { type StudyView, useStudy } from "../lab/useStudy.ts";
import {
  countText,
  luckAt,
  nameFor,
  otherText,
  Pile,
  RuleCurve,
  spans,
  unitOf,
  valueAt,
} from "../parts/Evidence.tsx";
import { Title } from "../parts/Frame.tsx";
import { Deciders } from "../parts/Methods.tsx";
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
  // Nothing is checked or opened behind the question whether to check.
  const allowed = isChecked(bench) ? step : 0;
  const { view, error, slow } = useStudy({
    desk,
    tried,
    judged: rule === null ? [] : candidates(tried, rule),
    rule,
    step: allowed,
    ahead: false,
    wide: true,
    delay: REST,
  });
  const info = useAsk(`market ${bench.study}`, (lab, options) => lab.market(place, options));
  const truth = useAsk(allowed === 5 && place.kind === "made" ? `truth ${bench.study}` : null, async (lab) =>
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
    // Whoever goes on wants to know about this rule. A search that ends later does not change it.
    toBest.current = false;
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

  const { checked, opened, step: shown } = view;
  const tries = view.trials ?? tried.length;
  const values = railValues(view, words);
  const other = otherText(view, words);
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
        about={other}
      />
    );
  if (shown >= 4 && verdict?.kind === "no-verdict")
    return <NoVerdictView verdict={verdict} values={values} onStep={to} onBack={back} />;

  const market = info.value;
  const name = nameOf(rule);
  const isBest = best !== undefined && nameOf(best.rule) === name;
  const own = place.kind === "own";
  const luck = luckAt(view, true);
  const half = luck === null ? null : pct(middle(luck.luck.best));
  const unit = unitOf(market);
  const [head, sub] = sentences(view, { tries, isBest, own, market }, words);
  const waiting = shown < step;
  /** The curve and the words still belong to the setting before, or the dots to a shorter list. */
  const stale = !view.current;
  const staleLuck = luck?.current !== true;
  const counted = countText(view, tried.length, words);
  const truthButton = (
    <button
      type="button"
      className="btn main"
      onClick={() => {
        if (!waiting) to(step < 5 ? step + 1 : 0);
      }}
    >
      {t(
        step === 0
          ? "do.show"
          : step === 3
            ? "do.open"
            : step === 4
              ? "do.verdict"
              : step < 5
                ? "do.next"
                : "build.restart",
      )}
    </button>
  );
  return (
    <div className="build">
      <div className="wrap two">
        <div className="set">
          <div className="o o3">
            <Title>{t("build.title")}</Title>
            {!own && <p className="where">{t("picked.not")}</p>}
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
            <Sliders rule={rule} unit={unit} onBench={onBench} />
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
                {t(`build.peek${unit}`)}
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
            <div className={staleLuck ? "lesson stale" : "lesson"}>
              {half !== null && luck !== null && shown !== 4 && (
                <p>
                  {luck.settings === 1
                    ? rich("build.lessonOne", { p: half })
                    : rich("build.lesson", { n: num(luck.settings), p: half })}
                </p>
              )}
              {counted !== null && !staleLuck && <p className="fine">{counted}</p>}
            </div>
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
                  <span>{rich("build.best", { p: pct(total(best.gross)) })}</span>
                </button>
              )}
            </div>
          </div>
        </div>
        <div className="right">
          <div className="top o o1">
            <div aria-live="polite" className={stale ? "stale" : ""}>
              <h2>{head}</h2>
              <p>{stale && slow ? t("build.busy") : sub}</p>
              {other !== null && <p className="fine">{other}</p>}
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
          <div className={stale ? "o o2 stale" : "o o2"}>
            <RuleCurve view={view} market={market} time={350} busy={stale || waiting} />
          </div>
          <div className="o o6">{truthButton}</div>
          <Rail values={values} current={shown} onStep={to} />
          {shown === 5 && verdict?.kind === "judgement" && (
            <div className="o o7">
              <Deciders judgement={verdict} />
            </div>
          )}
          <div className={staleLuck || stale ? "o o8 stale" : "o o8"}>
            <div className="pileh">
              <p>
                {shown === 4
                  ? t("build.luckFresh")
                  : luck === null || luck.settings === 1
                    ? t("build.luckOne")
                    : t("build.luck", { n: num(luck.settings) })}
              </p>
              <span>
                {t(own ? "build.dotsOwn" : "build.dots")}
                {rule.peek === true && shown < 2 && `. ${t("build.blind")}`}
              </span>
            </div>
            <Pile luck={luck?.luck ?? null} value={valueAt(view)} busy={staleLuck || stale} />
          </div>
        </div>
      </div>
    </div>
  );
}

interface SliderProps {
  readonly rule: BuiltRule;
  readonly unit: "" | ".bar";
  readonly onBench: Props["onBench"];
}

function Sliders({ rule, unit, onBench }: SliderProps) {
  const { t, num, dec } = useWords();
  const [first, second] = scales(rule.family);
  const [a, b] = settings(rule);
  const days = (value: number) => t(`build.days${unit}`, { n: num(value) });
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
  const settings = many?.settings ?? 1;
  const unit = unitOf(market);
  const raw = total(run.gross);
  if (step === 0 || checked === null)
    return [
      rich(own ? "build.0.own" : "build.0", { p: pct(raw) }),
      view.runs.length > 1 && isBest ? t("build.0.best", { n: num(view.runs.length) }) : t("build.0.text"),
    ];
  const paid = total(checked.paid);
  const k = num(above(many?.luck.best ?? [], paid));
  if (step === 1)
    return checked.leak === null
      ? [t("build.1.clean"), t("build.1.cleanText")]
      : [
          t(`build.1.leak${unit}`),
          rich("build.1.leakText", {
            p: pct(raw),
            q: pct(total(checked.known)),
          }),
        ];
  if (step === 2)
    return [
      rich("build.2", { p: pct(paid) }),
      t("rule.2.text", { n: num(changes(checked.known, checked.market.searchCloses)) }),
    ];
  const judged = strongest(view.runs.filter((one) => one.rule.peek !== true));
  const next = judged === undefined ? null : nameFor(judged.rule, unit, words);
  if (step === 3)
    return [
      tries === 1 ? t("build.3.one") : t("build.3", { n: num(tries) }),
      <>
        {settings === 1 ? t("build.3.oneText", { k }) : t("build.3.text", { k, s: num(settings) })}{" "}
        {market !== null && market.finalReturns > 0 && next !== null && t("judged.next", { name: next })}
      </>,
    ];
  if (step === 4)
    return [
      rich("build.4", {
        p: opened?.fresh == null ? "\u2013" : pct(total(opened.fresh)),
      }),
      opened?.fresh == null
        ? t("own.noNew")
        : !opened.isNew
          ? t("fresh.again")
          : own
            ? t("build.4.own", { span: spans(market, words)[1] })
            : t("build.4.text"),
    ];
  const verdict = opened?.verdict;
  const luck = verdict?.kind !== "judgement" || verdict.conclusion === "consistent with luck";
  const apart = verdict?.kind === "judgement" ? dissent(verdict) : null;
  return [
    t(luck ? "build.5.luck" : "build.5.beyond"),
    <>
      {settings === 1
        ? rich("build.5.one", { p: pct(paid), k })
        : rich("build.5.text", { p: pct(paid), n: num(settings), k })}
      {apart !== null && ` ${t(`verdict.apart.${apart}`)}`}
    </>,
  ];
}
