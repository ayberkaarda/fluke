import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { Judgement } from "../engine/api.ts";
import { useAddress, useAsk, usePage, useStill, useWords, type Words } from "../lab/context.tsx";
import { above, changes, dissent, isSplit, total } from "../lab/questions.ts";
import { whole } from "../lab/route.ts";
import { distinct, honest } from "../lab/rules.ts";
import { LUCKY, SKILLED } from "../lab/scenes.ts";
import { type StudyView, useStudy } from "../lab/useStudy.ts";
import { countText, luckAt, otherText, Pile, RuleCurve, valueAt } from "../parts/Evidence.tsx";
import { Title } from "../parts/Frame.tsx";
import { Deciders, MethodsTable } from "../parts/Methods.tsx";
import { Rail, railValues } from "../parts/Rail.tsx";
import { DisagreeView, Failure, LeakView, Loading, NoVerdictView } from "../parts/States.tsx";

type Which = "luck" | "skill";
/** How long each sentence stays while the truth plays by itself. */
const PAUSE = 5000;

/** The signature moment: one rule, one control, and what is left after each correction. */
export function RulePage({ query }: { readonly query: Readonly<Record<string, string>> }) {
  const words = useWords();
  const { t } = words;
  const { note } = usePage();
  const still = useStill();
  const [which, setWhich] = useState<Which>(query["case"] === "skill" ? "skill" : "luck");
  const [step, setStep] = useState(() => whole(query["step"], 0, 5, 0));
  const [playing, setPlaying] = useState(false);
  const [leakOpen, setLeakOpen] = useState(false);
  const acts = useRef<HTMLDivElement>(null);

  const scene = which === "luck" ? LUCKY : SKILLED;
  const question = useMemo(() => {
    const place = { kind: "made", world: scene.world } as const;
    return {
      desk: { study: `first ${which}`, place },
      tried: scene.tried,
      judged: distinct(scene.tried.map(honest)),
      rule: null,
      ahead: true,
      wide: false,
    };
  }, [which, scene]);
  const { view, error, slow, growing } = useStudy({ ...question, step });
  const truth = useAsk(step === 5 ? `truth ${which}` : null, async (lab) =>
    (await lab.engine()).truth((await lab.market(question.desk.place)).id),
  );
  const shown = view?.step ?? 0;

  useAddress(query, (next) => {
    setPlaying(false);
    setLeakOpen(false);
    setWhich(next["case"] === "skill" ? "skill" : "luck");
    setStep(whole(next["step"], 0, 5, 0));
  });
  // Whoever asks for less motion while it plays gets the step that is on the page, and the buttons.
  useEffect(() => {
    if (still) setPlaying(false);
  }, [still]);

  useEffect(() => {
    note({ ...(which === "skill" ? { case: which } : {}), ...(step > 0 ? { step: String(step) } : {}) });
  }, [note, which, step]);

  // The next step waits until this one is on the page, and then for as long as its sentence needs.
  useEffect(() => {
    if (!playing || shown !== step) return;
    if (step >= 5) {
      setPlaying(false);
      return;
    }
    const timer = setTimeout(() => {
      setStep(step + 1);
    }, PAUSE);
    return () => {
      clearTimeout(timer);
    };
  }, [playing, shown, step]);

  if (error !== null) return <Failure error={error} step={step} tries={null} />;
  if (view === null) return <Loading slow={slow} />;

  const to = (next: number) => {
    setPlaying(false);
    setLeakOpen(false);
    setStep(Math.max(0, Math.min(5, next)));
  };
  const other = () => {
    setWhich(which === "luck" ? "skill" : "luck");
    to(0);
  };
  const { checked, opened } = view;
  const tries = scene.tried.length;
  const values = railValues(view, words);
  const counted = countText(view, tries * 2, words);
  const verdict = opened?.verdict;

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
  const final = (
    <>
      <button type="button" className="btn main" onClick={other}>
        {t(which === "luck" ? "do.other" : "do.first")}
      </button>
      <button
        type="button"
        className="btn"
        onClick={() => {
          to(0);
        }}
      >
        {t("do.again")}
      </button>
    </>
  );
  if (shown === 5 && verdict?.kind === "judgement" && isSplit(verdict) && checked !== null)
    return (
      <DisagreeView
        judgement={verdict}
        paid={total(checked.paid)}
        truth={truth.value}
        values={values}
        onStep={to}
        acts={final}
        about={otherText(view, words)}
      />
    );
  if (shown >= 4 && verdict?.kind === "no-verdict")
    return (
      <NoVerdictView
        verdict={verdict}
        values={values}
        onStep={to}
        onBack={() => {
          to(0);
        }}
      />
    );

  const waiting = shown < step;
  const luck = luckAt(view, false);
  const value = valueAt(view);
  const better = luck === null ? null : above(luck.luck.best, value);
  const { title, body } = sentences(view, which, tries, verdict?.kind === "judgement" ? verdict : null, words);
  return (
    <div className="rule">
      <div className="sun">
        <section className="wrap stage">
          <div className="say" aria-live="polite">
            <Title>{title}</Title>
            {body}
            {shown === 1 && checked?.leak != null && (
              <button
                type="button"
                className="linklike"
                onClick={() => {
                  setPlaying(false);
                  setLeakOpen(true);
                }}
              >
                {t("do.leak")}
              </button>
            )}
          </div>
          <RuleCurve key={which} view={view} market={checked?.market ?? null} time={650} busy={waiting} />
          <div className="do">
            <div className="acts" ref={acts}>
              {step === 0 ? (
                <button
                  key="main"
                  type="button"
                  className="btn main"
                  onClick={() => {
                    setPlaying(!still);
                    setStep(1);
                  }}
                >
                  {t("do.show")}
                </button>
              ) : step === 5 && !waiting ? (
                final
              ) : (
                <>
                  <button
                    key="main"
                    type="button"
                    className="btn main"
                    onClick={() => {
                      if (playing) setPlaying(false);
                      else if (!waiting) to(step + 1);
                    }}
                  >
                    {t(playing ? "do.pause" : step === 4 ? "do.verdict" : step === 3 ? "do.open" : "do.next")}
                  </button>
                  <button
                    type="button"
                    className="btn"
                    onClick={() => {
                      to(step - 1);
                    }}
                  >
                    {t("do.back")}
                  </button>
                </>
              )}
              {waiting && slow && <span role="status">{t("state.loading")}</span>}
            </div>
            <p className="fine">{t(which === "luck" ? "picked.first" : "picked.skill")}</p>
          </div>
        </section>
      </div>
      <Rail values={values} current={shown} onStep={to} />
      <div className="paper">
        {shown === 5 && verdict?.kind === "judgement" && (
          <div className="wrap">
            <Deciders judgement={verdict} />
          </div>
        )}
        <section className="wrap low">
          <div className="txt">
            <h2>{pileTitle(shown, tries, words)}</h2>
            <p>{t("pile.text")}</p>
            {better === null ? (
              <p role="status">{growing === null ? "" : t("pile.growing", { n: words.num(growing) })}</p>
            ) : (
              <p className="count">
                <span className="num">{t("pile.count", { n: words.num(better) })}</span>
                <small>{t("pile.better")}</small>
              </p>
            )}
            {shown === 3 && counted !== null && <p className="fine">{counted}</p>}
          </div>
          <Pile luck={luck?.luck ?? null} value={value} busy={waiting} />
        </section>
        <section className="wrap">
          <Numbers view={view} />
        </section>
      </div>
    </div>
  );
}

function pileTitle(step: number, tries: number, { t, num }: Words): string {
  if (step === 4) return t("pile.fresh");
  return step < 3 ? t("pile.one") : t("pile.many", { n: num(tries) });
}

function Swap({ a, b, note }: { readonly a: string; readonly b: string; readonly note: string }) {
  return (
    <p className="change">
      <s className="num">{a}</s>
      <span aria-hidden="true">{"\u2192"}</span>
      <b className="num">{b}</b>
      <small>{note}</small>
    </p>
  );
}

function sentences(
  view: StudyView,
  which: Which,
  tries: number,
  judgement: Judgement | null,
  words: Words,
): { readonly title: ReactNode; readonly body: ReactNode } {
  const { t, rich, pct, num } = words;
  const { step, run, checked, opened, single, many } = view;
  const raw = total(run.gross);
  if (step === 0 || checked === null)
    return {
      title: rich("rule.0.title", { p: pct(raw) }),
      body: (
        <>
          <p>{t(which === "luck" ? "rule.0.luck" : "rule.0.skill")}</p>
          <p>
            <b>{t("rule.0.raw")}</b>
          </p>
        </>
      ),
    };
  const known = total(checked.known);
  const paid = total(checked.paid);
  const n = num(tries);
  const better = above(many?.luck.best ?? [], paid);
  if (step === 1)
    return checked.leak === null
      ? { title: t("rule.1.clean"), body: <p>{t("rule.1.cleanText")}</p> }
      : {
          title: t("rule.1.leak"),
          body: (
            <>
              <Swap a={pct(raw)} b={pct(known)} note={t("rule.years")} />
              <p>{t("rule.1.leakText")}</p>
            </>
          ),
        };
  if (step === 2)
    return {
      title: t("rule.2.title"),
      body: (
        <>
          <Swap a={pct(known)} b={pct(paid)} note={t("rule.years")} />
          <p>{t("rule.2.text", { n: num(changes(checked.known, checked.market.searchCloses)) })}</p>
        </>
      ),
    };
  if (step === 3)
    return {
      title: t("rule.3.title", { n }),
      body: (
        <>
          <Swap a={num(above(single?.luck.best ?? [], paid))} b={num(better)} note={t("rule.3.note", { n })} />
          <p>{t(better >= 50 ? "rule.3.many" : "rule.3.few", { n })}</p>
        </>
      ),
    };
  const fresh = opened?.fresh == null ? Number.NaN : total(opened.fresh);
  if (step === 4) {
    const worse = !(fresh > 0);
    return {
      title: t(worse ? "rule.4.worse" : "rule.4.better"),
      body: (
        <>
          <Swap a={pct(paid)} b={pct(fresh)} note={t("rule.4.note")} />
          <p>{t(opened?.isNew === false ? "fresh.again" : worse ? "rule.4.worseText" : "rule.4.betterText")}</p>
        </>
      ),
    };
  }
  const luck = judgement?.conclusion !== "not explained by luck alone";
  const apart = judgement === null ? null : dissent(judgement);
  const other = otherText(view, words);
  return {
    title: t(luck ? "verdict.luck" : "verdict.beyond"),
    body: (
      <>
        <p>
          {luck
            ? rich("rule.5.luckText", { p: pct(raw), q: pct(paid), n: num(better), r: pct(fresh) })
            : rich("rule.5.beyondText", { n: num(better) })}
        </p>
        <p>
          <b>{t(luck ? "rule.5.luckEnd" : "rule.5.beyondEnd")}</b>
        </p>
        {apart !== null && <p className="fine">{t(`verdict.apart.${apart}`)}</p>}
        {other !== null && <p className="fine">{other}</p>}
      </>
    ),
  };
}

/** All values of the charts as tables. Results appear here only after their step was reached. */
function Numbers({ view }: { readonly view: StudyView }) {
  const words = useWords();
  const { t, pct, dec, num } = words;
  const { run, checked, opened, step, many } = view;
  const counted = countText(view, Infinity, words);
  const closes = checked?.market.searchCloses;
  const verdict = opened?.verdict;
  const rows = [
    { name: "more.claimed", path: run.gross, from: 0 },
    { name: "more.known", path: checked?.known, from: 1 },
    { name: "more.paid", path: checked?.paid, from: 2 },
    { name: "more.fresh", path: opened?.fresh, from: 4 },
  ] as const;
  const turned = (name: (typeof rows)[number]["name"]) => {
    if (closes === undefined || name === "more.fresh") return "\u2013";
    return num(changes(name === "more.claimed" ? run.gross : (checked?.known ?? run.gross), closes));
  };
  return (
    <details className="more">
      <summary>{t("more.title")}</summary>
      <div className="cols">
        <div className="tablebox">
          <table>
            <caption>{t("more.steps")}</caption>
            <thead>
              <tr>
                <td />
                <th scope="col">{t("more.return")}</th>
                <th scope="col">{t("more.sharpe")}</th>
                <th scope="col">{t("more.changes")}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ name, path, from }) => (
                <tr key={name}>
                  <th scope="row">{t(name)}</th>
                  {path == null || step < from ? (
                    <td colSpan={3}>{t("rail.notYet")}</td>
                  ) : (
                    <>
                      <td>{pct(total(path))}</td>
                      <td>{dec(path.metrics.sharpe)}</td>
                      <td>{turned(name)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {step === 5 && verdict?.kind === "judgement" ? (
          <div>
            <MethodsTable judgement={verdict} />
            <p className="fine">
              {t("methods.pile")}:{" "}
              {t("pile.count", {
                n: num(above(many?.luck.best ?? [], total(checked?.paid ?? run.net))),
              })}
              . {t("methods.pileNote")}{" "}
              {t("methods.trials", {
                n: num(verdict.trials),
                m: num(Math.round(verdict.effectiveTrials)),
              })}{" "}
              {counted}
            </p>
          </div>
        ) : (
          <p>
            <b>{t("methods.title")}</b>
            <br />
            {t("rail.notYet")}
          </p>
        )}
      </div>
    </details>
  );
}
