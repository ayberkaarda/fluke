import { useCallback, useEffect, useRef, useState } from "react";
import { Chart } from "../charts/Chart.tsx";
import { drawGuess } from "../charts/guess.ts";
import type { Stage } from "../charts/stage.ts";
import type { Judgement, LuckResult, Path, Rule } from "../engine/api.ts";
import { type Asked, useAsk, useStill, useWords, type Words } from "../lab/context.tsx";
import type { Desk } from "../lab/lab.ts";
import { above, open, strongest, total } from "../lab/questions.ts";
import { distinct, honest } from "../lab/rules.ts";
import { ROUNDS, type Scene } from "../lab/scenes.ts";
import { useLuck } from "../lab/useStudy.ts";
import { Pile } from "../parts/Evidence.tsx";
import { Title } from "../parts/Frame.tsx";
import { Deciders } from "../parts/Methods.tsx";
import { Failure } from "../parts/States.tsx";

/** What is known about a round once it was opened. It is kept for the table at the end. */
export interface Answer {
  readonly guess: boolean;
  readonly skill: boolean;
  readonly beyond: boolean;
  readonly tries: number;
  readonly better: number;
  readonly fresh: number;
}

export interface Game {
  readonly round: number;
  readonly answers: readonly Answer[];
  /** The guess of the current round, before its answer has arrived. */
  readonly guess: boolean | null;
  readonly over: boolean;
}

export const NEW_GAME: Game = { round: 0, answers: [], guess: null, over: false };

interface Shown {
  readonly rule: Rule;
  readonly old: Path;
}

interface Opened {
  readonly fresh: Path | null;
  readonly skill: boolean;
  readonly judgement: Judgement | null;
}

export function GuessPage({ game, onGame }: { readonly game: Game; readonly onGame: (game: Game) => void }) {
  const words = useWords();
  const { t, num } = words;
  const still = useStill();
  const { round, answers, guess, over } = game;
  const scene = ROUNDS[round] as Scene;
  const desk: Desk = { study: `guess ${String(round)}`, place: { kind: "made", world: scene.world } };
  const name = String(round);
  const heading = useRef<HTMLDivElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  const low = useRef<HTMLElement>(null);
  /** Where the focus goes when the next part of the game is on the page. */
  const [follow, setFollow] = useState<"none" | "guess" | "answer">("none");

  const shown = useAsk<Shown>(`round ${name}`, (lab, options) =>
    lab.keep(
      `round ${name}`,
      async (_, own) => {
        // The rule on the page is the one that the verdict is going to be about.
        const best = strongest(await lab.results(desk, scene.tried, own));
        if (best === undefined) throw new Error("A round has no rule");
        return {
          rule: best.rule,
          old: (await lab.result(desk, best.rule, own)).net,
        };
      },
      options,
    ),
  );
  const luck = useLuck(desk.place, shown.current ? scene.tried : null, "search");
  // The new data and the true answer are only asked for after the guess.
  const opened = useAsk<Opened>(guess === null || !shown.current ? null : `answer ${name}`, (lab, options) =>
    lab.keep(
      `answer ${name}`,
      async (engine, own) => {
        if (shown.value === null) throw new Error("There is nothing to answer");
        const { fresh, verdict } = await open(lab, desk, distinct(scene.tried.map(honest)), own);
        const market = await lab.market(desk.place, own);
        const truth = await engine.truth(market.id);
        return {
          fresh,
          skill: truth.hasSignal,
          judgement: verdict.kind === "judgement" ? verdict : null,
        };
      },
      options,
    ),
  );
  const freshLuck = useLuck(
    desk.place,
    opened.current && opened.value?.fresh != null && shown.value !== null ? [shown.value.rule] : null,
    "final",
  );
  const answer: Answer | null =
    guess === null || !opened.current || opened.value === null || shown.value === null || !luck.current || luck.value === null || !freshLuck.current
      ? null
      : {
          guess,
          skill: opened.value.skill,
          beyond: opened.value.judgement?.conclusion === "not explained by luck alone",
          tries: scene.tried.length,
          better: above(luck.value.luck.best, total(shown.value.old)),
          fresh: opened.value.fresh === null ? Number.NaN : total(opened.value.fresh),
        };
  const done = answer !== null;
  const ready = shown.current;

  useEffect(() => {
    if (follow === "answer" && done) {
      next.current?.focus({ preventScroll: true });
      low.current?.scrollIntoView({ block: "nearest", behavior: still ? "auto" : "smooth" });
      setFollow("none");
    } else if (follow === "guess" && guess === null) {
      // The next market takes a moment. Until its buttons can be pressed, the heading has the focus.
      if (!ready) {
        scrollTo({ top: 0, behavior: still ? "auto" : "smooth" });
        heading.current?.querySelector<HTMLElement>("[data-title]")?.focus({ preventScroll: true });
        return;
      }
      first.current?.focus({ preventScroll: true });
      setFollow("none");
    }
  }, [follow, done, guess, still, ready]);

  const asked: readonly Asked<unknown>[] = [shown, luck, opened, freshLuck];
  const error = asked.find((one) => one.error !== null)?.error ?? null;
  if (error !== null) return <Failure error={error} step={null} tries={null} />;
  const slow = asked.some((one) => one.slow);

  const all: readonly (Answer | null)[] = ROUNDS.map((_, i) => (i === round && answer !== null ? answer : (answers[i] ?? null)));
  const score = (
    <ol className="score" aria-label={t("guess.all")}>
      {all.map((one, i) => (
        <li key={i} className={i === round && !over ? "now" : ""}>
          <b>{i + 1}</b>
          {t(one === null ? "guess.open" : one.guess === one.skill ? "guess.right" : "guess.wrong")}
        </li>
      ))}
    </ol>
  );
  const goOn = () => {
    if (answer === null) return;
    if (round === ROUNDS.length - 1) {
      onGame({ ...game, answers: [...answers, answer], over: true });
      setFollow("none");
    } else {
      onGame({ round: round + 1, answers: [...answers, answer], guess: null, over: false });
      setFollow("guess");
    }
  };

  return (
    <div className="guessing">
      <div className="sun">
        <section className="wrap stage">
          <div className="ask" ref={heading}>
            <Title>{t("guess.title")}</Title>
            <p>{t("guess.ask", { i: num(round + 1) })}</p>
            <div className="guess" role="group" aria-label={t("guess.yours")}>
              {[true, false].map((skill) => (
                <button
                  key={String(skill)}
                  ref={skill ? first : null}
                  type="button"
                  className="btn"
                  aria-pressed={guess === skill}
                  disabled={guess !== null || !shown.current}
                  onClick={() => {
                    onGame({ ...game, guess: skill });
                    setFollow("answer");
                  }}
                >
                  {t(skill ? "guess.skill" : "guess.luck")}
                  {guess === skill && <small>{t("guess.your")}</small>}
                </button>
              ))}
            </div>
          </div>
          <GuessChart
            old={shown.current ? (shown.value?.old ?? null) : null}
            fresh={done ? (opened.value?.fresh ?? null) : null}
            luck={done ? (luck.value?.luck ?? null) : null}
            freshLuck={done ? (freshLuck.value?.luck ?? null) : null}
            busy={!shown.current || (guess !== null && !done)}
          />
        </section>
      </div>
      <div className="paper">
        <section className="wrap low" ref={low} aria-live="polite">
          {over ? (
            <Result
              all={all.filter((one) => one !== null)}
              onAgain={() => {
                onGame(NEW_GAME);
                setFollow("guess");
              }}
            />
          ) : answer !== null ? (
            <>
              <div className="answer">
                <p className="q">{t(answer.guess === answer.skill ? "guess.yes" : "guess.no")}</p>
                <h2 className="big">{t(answer.skill ? "guess.skill" : "guess.luck")}</h2>
                <p>{reason(answer, words)}</p>
                {score}
                <button type="button" className="btn main" ref={next} onClick={goOn}>
                  {t(round < ROUNDS.length - 1 ? "guess.next" : "guess.see")}
                </button>
              </div>
              <div>
                <p className="q">
                  {t(answer.tries === 1 ? "guess.pileOne" : "guess.pile", {
                    n: num(answer.tries),
                    k: num(answer.better),
                  })}
                </p>
                <p>{t("guess.dots")}</p>
                <Pile
                  luck={luck.value?.luck ?? null}
                  value={shown.value === null ? 0 : total(shown.value.old)}
                />
                <p className="q shows">
                  {t("guess.rule")} {t(answer.beyond ? "says.beyond" : "says.luck")}
                </p>
                {opened.value?.judgement != null && <Deciders judgement={opened.value.judgement} />}
              </div>
            </>
          ) : (
            <>
              <div className="answer">
                <p className="q">{t("guess.all")}</p>
                {score}
              </div>
              <div className="wait">
                <h2>{slow ? t("state.loading") : t("guess.later")}</h2>
                <p>{slow ? t("state.loadingText") : t("guess.laterText")}</p>
              </div>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

function reason({ skill, beyond, tries, fresh }: Answer, { t, rich, num, pct }: Words) {
  const values = { n: num(tries), p: pct(fresh) };
  if (!skill) return rich(tries === 1 ? "guess.noneOne" : "guess.none", values);
  if (!beyond) return t(tries === 1 ? "guess.weakOne" : "guess.weak", values);
  return rich(tries === 1 ? "guess.found" : "guess.foundMany", values);
}

function Result({ all, onAgain }: { readonly all: readonly Answer[]; readonly onAgain: () => void }) {
  const { t, num, pct } = useWords();
  const again = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    again.current?.focus({ preventScroll: true });
  }, []);
  return (
    <>
      <div className="answer">
        <p className="q">{t("guess.result")}</p>
        <h2 className="big">{t("guess.score", { k: num(all.filter((one) => one.guess === one.skill).length) })}</h2>
        <p>{t("guess.blind")}</p>
        <button type="button" className="btn main" ref={again} onClick={onAgain}>
          {t("guess.replay")}
        </button>
      </div>
      <div>
        <p className="q">{t("guess.apart")}</p>
        <div className="tablebox">
          <table>
            <thead>
              <tr>
                {(["market", "answer", "tries", "better"] as const).map((column) => (
                  <th key={column} scope="col">
                    {t(`guess.${column}`)}
                  </th>
                ))}
                <th scope="col">{t("rail.4")}</th>
              </tr>
            </thead>
            <tbody>
              {all.map((one, i) => (
                <tr key={i}>
                  <th scope="row">{i + 1}</th>
                  <td>{t(one.skill ? "guess.skill" : "guess.luck")}</td>
                  <td>{num(one.tries)}</td>
                  <td>{num(one.better)}</td>
                  <td>{pct(one.fresh)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

interface ChartProps {
  readonly old: Path | null;
  readonly fresh: Path | null;
  readonly luck: LuckResult | null;
  readonly freshLuck: LuckResult | null;
  readonly busy: boolean;
}

const FLAT = new Float64Array([1, 1]);

function GuessChart({ old, fresh, luck, freshLuck, busy }: ChartProps) {
  const words = useWords();
  const draw = useCallback(
    (stage: Stage) => {
      const { t, num, pct } = words;
      const later = t("span.years", { n: num(2) });
      drawGuess(
        stage,
        { old: old?.capital ?? FLAT, fresh: fresh?.capital ?? null, luck, freshLuck },
        {
          old: t("chart.old", { span: t("span.years", { n: num(3) }) }),
          fresh: t("chart.new", { span: later }),
          freshShort: t("chart.newShort", { span: later }),
          closed: t("chart.closed"),
          lines: t("guess.lines"),
          oldEnd: old === null ? "" : pct(total(old)),
          freshEnd: fresh === null ? "" : pct(total(fresh)),
        },
      );
    },
    [words, old, fresh, luck, freshLuck],
  );
  const p = old === null ? "" : words.pct(total(old));
  const label =
    old === null
      ? words.t("chart.empty")
      : fresh === null
        ? words.t("chart.curve", { p })
        : words.t("chart.curveOpen", { p, q: words.pct(total(fresh)) });
  return <Chart draw={draw} label={label} className="curve" busy={busy} />;
}

