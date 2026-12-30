import { type DragEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import { Chart } from "../charts/Chart.tsx";
import { drawPile } from "../charts/pile.ts";
import type { Stage } from "../charts/stage.ts";
import { type CsvProblem, LIMITS, type MarketInfo } from "../engine/api.ts";
import type { Key } from "../messages/index.ts";
import { usePage, useWords } from "../lab/context.tsx";
import { LabError, type Place as AnyPlace, watched } from "../lab/lab.ts";
import { linesOf } from "../lab/ownFile.ts";
import { luckOf, WORLDS } from "../lab/questions.ts";
import { start } from "../lab/rules.ts";
import { daily, spans } from "../parts/Evidence.tsx";
import { LinkTo, Title } from "../parts/Frame.tsx";

export type OwnState =
  | { readonly kind: "choose" }
  | { readonly kind: "working"; readonly name: string; readonly done: number | null; readonly values: Float64Array }
  | {
      readonly kind: "refused";
      readonly name: string;
      readonly size: number;
      readonly problems: readonly CsvProblem[];
      readonly more: number;
      readonly lines: ReadonlyMap<number, string>;
    }
  | { readonly kind: "ready"; readonly place: Place; readonly market: MarketInfo }
  | { readonly kind: "stopped"; readonly error: LabError };

type Place = Extract<AnyPlace, { kind: "own" }>;

export const CHOOSE: OwnState = { kind: "choose" };

interface Props {
  readonly state: OwnState;
  readonly onState: (change: (old: OwnState) => OwnState) => void;
  /** Take these prices to the builder. */
  readonly onBuild: () => void;
}

/** How many findings the page lists. The rest is counted. */
const LISTED = 5;

export function PricesPage({ state, onState, onBuild }: Props) {
  const { t } = useWords();
  const { lab, restart } = usePage();
  const work = useRef<AbortController | null>(null);
  const card = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState(false);
  const moved = useRef(false);

  // Whoever leaves the page stops the work that this page has started.
  useEffect(
    () => () => {
      work.current?.abort();
      onState((old) => (old.kind === "working" ? CHOOSE : old));
    },
    [onState],
  );
  // The focus follows to the new card, because the button that was pressed is gone.
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    card.current?.focus({ preventScroll: true });
  }, [state.kind]);

  const read = async (file: File) => {
    work.current?.abort();
    const control = new AbortController();
    work.current = control;
    moved.current = true;
    const set = (next: OwnState) => {
      if (!control.signal.aborted) onState(() => next);
    };
    set({ kind: "working", name: file.name, done: null, values: new Float64Array(0) });
    const refuse = async (problems: readonly CsvProblem[], more: number) => {
      const isText = !problems.some((one) => one.code === "not-text" || one.code === "file-too-large");
      const numbers = isText ? problems.flatMap((one) => (one.line === null ? [] : [one.line])) : [];
      const lines = await linesOf(file, numbers);
      moved.current = true;
      set({ kind: "refused", name: file.name, size: file.size, problems, more, lines });
    };
    try {
      if (file.size > LIMITS.csvBytes) {
        await refuse([{ line: null, code: "file-too-large" }], 0);
        return;
      }
      const answer = await watched(
        async (options) => {
          const engine = await lab.engine();
          return engine.readCsv(file, file.name, options);
        },
        control.signal,
        { lab },
      );
      if (answer.kind === "refused") {
        await refuse(answer.problems, answer.more);
        return;
      }
      const place: Place = {
        kind: "own",
        id: answer.market.id,
        file,
        name: file.name,
      };
      lab.adopt(place, answer.market);
      let values = new Float64Array(0);
      await watched(
        (options) => luckOf(lab, place, [start("crossings", false)], "search", options),
        control.signal,
        {
          lab,
          onProgress: (progress) => {
            if (progress.stage !== "luck") return;
            if (progress.values !== undefined) {
              const longer = new Float64Array(values.length + progress.values.length);
              longer.set(values);
              longer.set(progress.values, values.length);
              values = longer;
            }
            set({ kind: "working", name: file.name, done: progress.done, values });
          },
        },
      );
      moved.current = true;
      set({ kind: "ready", place, market: answer.market });
    } catch (cause) {
      moved.current = true;
      set({ kind: "stopped", error: cause instanceof LabError ? cause : new LabError("worker-failed", { cause }) });
    }
  };
  const reset = () => {
    work.current?.abort();
    moved.current = true;
    onState(() => CHOOSE);
  };

  const over = (event: DragEvent) => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    setDragging(true);
  };
  const drop = (event: DragEvent) => {
    event.preventDefault();
    setDragging(false);
    const file = event.dataTransfer.files[0];
    if (file !== undefined) void read(file);
  };

  const another = (
    <div className="acts">
      <Picker label={t("own.another")} onFile={read} />
    </div>
  );
  return (
    <div
      className="own"
      onDragOver={over}
      onDragLeave={(event) => {
        if (event.relatedTarget === null) setDragging(false);
      }}
      onDrop={drop}
    >
      <div className="sun">
        <section className="wrap stage">
          <div className="say">
            <Title>{t("own.title")}</Title>
            <p>{t("own.text")}</p>
            <p>{t("own.gone")}</p>
          </div>
          <div ref={card} tabIndex={-1} className="holder">
            {dragging ? (
              <div className="card drop over">
                <h2>{t("own.letGo")}</h2>
              </div>
            ) : state.kind === "choose" ? (
              <div className="card drop">
                <h2>{t("own.drop")}</h2>
                <p>{t("own.or")}</p>
                <Picker label={t("own.choose")} onFile={read} />
                <p>{t("own.limits")}</p>
              </div>
            ) : state.kind === "working" ? (
              <Working state={state} onStop={reset} />
            ) : state.kind === "refused" ? (
              <Refused state={state} another={another} />
            ) : state.kind === "stopped" ? (
              <div className="card" role="alert">
                <h2>{t("state.error")}</h2>
                <p>{t(state.error.trouble === "worker-timeout" ? "state.errorText" : state.error.trouble === "worker-missing" ? "state.errorOffline" : "state.errorOther")}</p>
                <div className="acts">
                  <button
                    type="button"
                    className="btn main"
                    onClick={() => {
                      restart();
                      reset();
                    }}
                  >
                    {t("state.retry")}
                  </button>
                </div>
              </div>
            ) : (
              <Ready market={state.market} name={state.place.name} onBuild={onBuild} onOther={reset} />
            )}
          </div>
        </section>
      </div>
      <div className="paper">
        <section className="wrap low">
          <div>
            <h2 className="h3">{t("own.needs")}</h2>
            <p>
              {t("own.needsText")} <b>{t("own.needsNames")}</b>
            </p>
          </div>
          <div>
            <h2 className="h3">{t("own.looks")}</h2>
            <pre className="raw" translate="no">
              {"date,close\n2016-01-04,100.00\n2016-01-05,101.25"}
            </pre>
          </div>
          <div>
            <h2 className="h3">{t("own.unknown")}</h2>
            <p>{t("own.unknownText")}</p>
          </div>
        </section>
      </div>
    </div>
  );
}

function Picker({ label, onFile }: { readonly label: string; readonly onFile: (file: File) => Promise<void> }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <button
        type="button"
        className="btn main"
        onClick={() => {
          input.current?.click();
        }}
      >
        {label}
      </button>
      <input
        ref={input}
        type="file"
        accept=".csv,.txt,text/csv,text/plain"
        hidden
        aria-label={label}
        onChange={(event) => {
          const file = event.target.files?.[0];
          // The same file can be chosen again after it was corrected.
          event.target.value = "";
          if (file !== undefined) void onFile(file);
        }}
      />
    </>
  );
}

function Working({ state, onStop }: { readonly state: Extract<OwnState, { kind: "working" }>; readonly onStop: () => void }) {
  const { t, num, pct } = useWords();
  const { done, values } = state;
  // The scale stays while the pile grows, so that no dot moves to another column.
  const draw = useCallback(
    (stage: Stage) => {
      drawPile(
        stage,
        values,
        null,
        {
          rule: "",
          pct: (share) => pct(share),
          beyond: (count, end) => t("chart.beyond", { n: num(count), p: end }),
        },
        [-1, 2],
      );
    },
    [values, pct, num, t],
  );
  return (
    <div className="card">
      <h2>{t(done === null ? "own.reading" : "own.making")}</h2>
      <p>{done === null ? state.name : t("own.makingText")}</p>
      <p className="amount" role="status">
        {done === null ? "" : t("pile.count", { n: num(Math.min(WORLDS, done)) })}
      </p>
      <Chart draw={draw} className="growing" busy label={t("pile.growing", { n: num(values.length) })} />
      <div className="acts">
        <button type="button" className="btn" onClick={onStop}>
          {t("own.stop")}
        </button>
      </div>
    </div>
  );
}

function Refused({
  state,
  another,
}: {
  readonly state: Extract<OwnState, { kind: "refused" }>;
  readonly another: ReactNode;
}) {
  const { t, num } = useWords();
  const { problems, more, lines, name, size } = state;
  const only = problems.length === 1 ? problems[0] : undefined;
  if (only?.code === "file-too-large")
    return (
      <div className="card" role="alert">
        <h2>{t("own.large")}</h2>
        <p className="amount">{t("own.size", { n: num(size) })}</p>
        <p className="named">{t("own.largeText", { name, n: num(LIMITS.csvBytes) })}</p>
        <p>
          <b>{t("own.helps")}</b> {t("own.helpsText")}
        </p>
        {another}
      </div>
    );
  if (only?.code === "not-text")
    return (
      <div className="card" role="alert">
        <h2>{t("own.binary")}</h2>
        <p>{t("own.binaryText", { name })}</p>
        {another}
      </div>
    );
  const count = problems.length + more;
  const inLines = problems.every((one) => one.line !== null);
  return (
    <div className="card" role="alert">
      <h2>{!inLines ? t("own.badFile") : count === 1 ? t("own.badOne") : t("own.bad", { n: num(count) })}</h2>
      <p>{t("own.badText")}</p>
      <table className="errs">
        <thead>
          <tr>
            <th scope="col">{t("own.line")}</th>
            <th scope="col">{t("own.inFile")}</th>
            <th scope="col">{t("own.wrong")}</th>
          </tr>
        </thead>
        <tbody>
          {problems.map((one, i) => (
            <tr key={i}>
              <td>{one.line ?? "\u2013"}</td>
              <td className="raw">{(one.line === null ? undefined : lines.get(one.line)) ?? one.text ?? "\u2013"}</td>
              <td>
                {t(`csv.${one.code}` as Key, {
                  n: num(one.number ?? limitOf(one)),
                  text: one.text ?? "",
                  column: one.column ?? "close",
                  other: String(one.other ?? ""),
                })}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {more > 0 && <p>{t("own.andMore", { n: num(more) })}</p>}
      {another}
    </div>
  );
}

function limitOf({ code }: CsvProblem): number {
  if (code === "line-too-long") return LIMITS.csvLine;
  if (code === "too-many-columns") return LIMITS.csvColumns;
  return LIMITS.csvRows;
}

interface ReadyProps {
  readonly market: MarketInfo;
  readonly name: string;
  readonly onBuild: () => void;
  readonly onOther: () => void;
}

function Ready({ market, name, onBuild, onOther }: ReadyProps) {
  const words = useWords();
  const { t, num } = words;
  // Prices by the hour have a time of day. Those by the week have none.
  const date = market.barsPerYear > 400 ? words.moment : words.date;
  const [old, later] = spans(market, words);
  const all = market.searchReturns + market.finalReturns + 1;
  const found = market.findings.length + market.moreFindings;
  const twice = market.findings.some((one) => one.kind === "duplicate");
  const more = found - Math.min(LISTED, market.findings.length);
  return (
    <div className="card">
      <h2>
        {t("own.ready", {
          span: t(daily(market) ? "span.days" : "span.prices", { n: num(all) }),
        })}
      </h2>
      <p>
        {t("own.span", {
          name,
          a: date(market.firstTime),
          b: date(market.lastTime),
        })}
      </p>
      <h3>{found === 0 ? t("own.clean") : t(twice ? "own.knowTwice" : "own.know", { n: num(found) })}</h3>
      {found > 0 && (
        <ol className="found">
          {market.findings.slice(0, LISTED).map((one, i) => (
            <li key={i}>
              {t(`own.found.${one.kind}`, { date: date(one.time) })}
              <span>{t(`own.more.${one.kind}`, { n: num(Math.round(one.number ?? 0)) })}</span>
            </li>
          ))}
          {more > 0 && <li>{t("own.andMore", { n: num(more) })}</li>}
        </ol>
      )}
      <p>
        {market.finalReturns === 0 ? (
          t("own.noNew")
        ) : (
          <>
            {t("own.split", { a: old })} <b>{t("own.splitClosed", { b: later })}</b> {t("own.splitUntil")}
          </>
        )}
      </p>
      {market.searchReturns < LIMITS.verdictReturns && <p>{t("own.short")}</p>}
      <div className="acts">
        <LinkTo place="build" className="btn main" onPress={onBuild}>
          {t("own.build")}
        </LinkTo>
        <button type="button" className="btn" onClick={onOther}>
          {t("own.other")}
        </button>
      </div>
    </div>
  );
}
