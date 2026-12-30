import { useCallback, useMemo, useState } from "react";
import { Chart } from "../charts/Chart.tsx";
import { drawKept, drawSilence, drawWeeks, isOutside, mainRange, wasRight } from "../charts/forecast.ts";
import type { Stage } from "../charts/stage.ts";
import type { Coverage, ForecastData, ForecastPeriod } from "../engine/api.ts";
import { howFar, restOf, silenceOf, wayOf } from "../lab/cast.ts";
import { useAddress, useAsk, usePage, useWords, type Words } from "../lab/context.tsx";
import { whole } from "../lab/route.ts";
import { Title } from "../parts/Frame.tsx";
import { Failure, Loading, StateView } from "../parts/States.tsx";

export function ForecastPage({ query }: { readonly query: Readonly<Record<string, string>> }) {
  const { t } = useWords();
  const asked = useAsk("forecast", (lab) => lab.keep("forecast", (engine) => engine.forecast()));
  if (asked.error !== null) return <Failure error={asked.error} step={null} tries={null} />;
  if (asked.value === null) return <Loading slow={asked.slow} />;
  // Every sentence of this place is about weeks, so a file about days would be told wrongly.
  if (asked.value.kind !== "forecast" || asked.value.data.unit !== "week")
    return (
      <StateView title={t("cast.missing")} acts={null}>
        <p>{t(asked.value.kind === "missing" ? "cast.missingText" : "cast.unreadable")}</p>
      </StateView>
    );
  return <Forecast data={asked.value.data} query={query} />;
}

const REGIMES = ["calm", "usual", "stormy", "all"] as const;

/** The promise of 90 in 100 for each regime. */
function kept90(data: ForecastData): readonly Coverage[] {
  return REGIMES.map((regime) => data.coverage.find((one) => one.regime === regime && Math.abs(one.promised - 0.9) < 1e-9)).filter(
    (one) => one !== undefined,
  );
}

function Forecast({ data, query }: { readonly data: ForecastData; readonly query: Readonly<Record<string, string>> }) {
  const words = useWords();
  const { t, num, part, pct } = words;
  const { note, visit } = usePage();
  const { periods } = data;
  const quiet = periods.findIndex((period, i) => i > 6 && period.opinion === "none");
  const weekIn = (from: Readonly<Record<string, string>>, otherwise: number) =>
    whole(from["week"], 1, periods.length, otherwise) - 1;
  const [now, setNow] = useState(() => weekIn(query, visit.week ?? Math.max(0, quiet) + 1));
  useAddress(query, (next) => {
    setNow(weekIn(next, Math.max(0, quiet) + 1));
  });
  const period = periods[now] as ForecastPeriod;
  const rows = useMemo(() => kept90(data), [data]);
  const every = data.coverage.filter((one) => one.regime === "all").sort((a, b) => a.promised - b.promised);
  const total = rows.find((row) => row.regime === "all");
  const shareIn = (regime: Coverage["regime"]) => share(rows.find((row) => row.regime === regime));
  const opinions = periods.filter((one) => one.opinion !== "none");
  const right = opinions.filter((one) => wasRight(one) === true).length;
  const weeksInAll = data.alwaysUp.answered;
  const forced = data.abstention.find((one) => one.answered === weeksInAll);
  const spoken = data.opinions;
  const { answer, missed, apart } = useMemo(() => howFar(data.coverage), [data]);
  const way = wayOf(spoken, weeksInAll);
  const rest = forced === undefined ? null : restOf(spoken, forced);
  const silent = silenceOf(spoken, forced);

  const weeks = useCallback(
    (stage: Stage) => {
      drawWeeks(stage, data, now, {
        pct,
        which: t("cast.which"),
        legendRange: t("cast.legendRange"),
        legendOpinion: t("cast.legendOpinion"),
        part: (from, to) => t("cast.shown", { a: num(from), b: num(to) }),
      });
    },
    [data, now, pct, num, t],
  );
  const keptChart = useCallback(
    (stage: Stage) => {
      drawKept(stage, rows, {
        part,
        exact: (share) => part(share, 1),
        promised: t("cast.promised"),
        names: rows.map((row) => t(`cast.${row.regime}`)),
      });
    },
    [rows, part, t],
  );
  const silence = useCallback(
    (stage: Stage) => {
      drawSilence(stage, data, {
        part,
        title: t("cast.byShare"),
        model: t("cast.model"),
        coin: t("cast.coin"),
      });
    },
    [data, part, t],
  );
  const share = (row: Coverage | undefined) => (row === undefined ? "\u2013" : part(row.kept / row.periods, 1));
  const named = (row: Coverage) =>
    t("cast.apartItem", { name: t(`cast.${row.regime}`).toLocaleLowerCase(words.locale), p: share(row) });
  const outOf = (k: number, n: number) => t("cast.kept", { k: num(k), n: num(n) });

  return (
    <div className="cast">
      <div className="sun">
        <section className="wrap stage">
          <div className="say">
            <Title>
              {t(`cast.far.${answer}`)} <br />
              {t(`cast.way.${way}`)}
            </Title>
            <p className="cap">{t("cast.legend")}</p>
            <label className="week">
              <span>
                {t("cast.week")}
                <b className="num">{num(data.first + now)}</b>
              </span>
              <input
                type="range"
                min={0}
                max={periods.length - 1}
                value={now}
                aria-valuetext={t("cast.weekN", { n: num(data.first + now) })}
                onChange={(event) => {
                  const next = Number(event.target.value);
                  setNow(next);
                  visit.week = next + 1;
                  note({ week: String(next + 1) });
                }}
              />
            </label>
            <dl className="read" aria-live="polite">
              <div>
                <dt>{t("cast.far")}</dt>
                <dd>
                  <Far period={period} />
                </dd>
              </div>
              <div>
                <dt>{t("cast.which")}</dt>
                <dd>
                  {t(period.opinion === "none" ? "cast.none" : `cast.${period.opinion}`)}
                  <small>
                    {t(period.opinion === "none" ? "cast.silent" : wasRight(period) === true ? "cast.right" : "cast.wrong", {
                      c: chance(period, words),
                    })}
                  </small>
                </dd>
              </div>
            </dl>
          </div>
          <Chart
            draw={weeks}
            className="weeks"
            label={t("cast.label", {
              n: num(periods.length),
              k: num(periods.filter(isOutside).length),
              m: num(opinions.length),
              r: num(right),
            })}
          />
        </section>
      </div>
      <div className="facts">
        <div className="wrap">
          <dl>
            <div>
              <dt>{t("cast.fact1", { k: num(Math.round((total?.promised ?? 0) * (total?.periods ?? 0))) })}</dt>
              <dd>{total === undefined ? "\u2013" : outOf(total.kept, total.periods)}</dd>
            </div>
            <div>
              <dt>{t("cast.fact2")}</dt>
              <dd>{outOf(spoken.answered, weeksInAll)}</dd>
            </div>
            <div>
              <dt>{t(way === "none" ? "cast.fact3.none" : way === "no" ? "cast.fact3.no" : "cast.fact3")}</dt>
              <dd>{outOf(spoken.right, spoken.answered)}</dd>
            </div>
          </dl>
        </div>
      </div>
      <div className="paper">
        <div className="wrap low">
          <section>
            <h2>{t("cast.does")}</h2>
            <p>
              {answer === "almost" && missed !== null
                ? t(`cast.almost.${missed.direction}`, {
                    k: num(missed.worst.kept),
                    n: num(Math.round(missed.worst.promised * missed.worst.periods)),
                  })
                : t(`cast.all.${answer === "almost" ? "in" : answer}`)}{" "}
              {apart.length > 0 && `${t("cast.apart", { list: apart.map(named).join(", ") })} `}
              {t("cast.goal")}
            </p>
            <Chart
              draw={keptChart}
              className="pile"
              label={t("cast.calLabel", {
                a: shareIn("calm"),
                b: shareIn("usual"),
                c: shareIn("stormy"),
                d: shareIn("all"),
              })}
            />
            <div className="tablebox">
              <table>
                <caption>{t("cast.every", { n: num(total?.periods ?? 0) })}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t("cast.promisedRow")}</th>
                    {every.map((one) => (
                      <th key={one.promised} scope="col">
                        {num(Math.round(one.promised * one.periods))}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <th scope="row">{t("cast.keptRow")}</th>
                    {every.map((one) => (
                      <td key={one.promised}>{num(one.kept)}</td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
          <section>
            <h2>{t(`cast.silence.${silent}`)}</h2>
            <p>
              {spoken.answered > 0 &&
                t("cast.spoken", {
                  k: num(spoken.right),
                  n: num(spoken.answered),
                })}{" "}
              {rest !== null &&
                spoken.answered > 0 &&
                `${t("cast.rest", { k: num(rest.right), n: num(rest.answered) })} `}
              {t("cast.forced", {
                u: num(data.alwaysUp.right),
                m: num(weeksInAll),
              })}{" "}
              {(silent === "more" || silent === "less") && t("cast.notWhy")}
            </p>
            <Chart
              draw={silence}
              className="pile"
              label={t("cast.silLabel", {
                list: data.abstention
                  .map((one) =>
                    t("cast.silItem", { p: part(one.right / one.answered), q: part(one.answered / data.alwaysUp.answered) }),
                  )
                  .join(", "),
              })}
            />
            <p className="fine">
              {t("cast.learned", { n: num(data.learned), m: num(weeksInAll) })}{" "}
              {t("cast.source", { commit: data.commit, seed: String(data.seed) })}
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}

function Far({ period }: { readonly period: ForecastPeriod }) {
  const { rich, pct, num } = useWords();
  const { low, high, promised } = mainRange(period);
  return (
    <>
      {rich("cast.range", { p: pct(low, 1), q: pct(high, 1) })}
      <small>
        {rich(isOutside(period) ? "cast.outside" : "cast.inside", {
          k: num(Math.round(promised * 100)),
          p: pct(period.result, 1),
        })}
      </small>
    </>
  );
}

/** The chance of a rise in whole numbers. 50.3 must not look like 50 when there is an opinion. */
function chance({ rise, opinion }: ForecastPeriod, { t, num }: Words): string {
  const [a, b] = [Math.round(rise.low * 100), Math.round(rise.high * 100)];
  if (opinion === "up" && a === 50) return t("cast.chanceOver", { b: num(b) });
  if (opinion === "down" && b === 50) return t("cast.chanceUnder", { a: num(a) });
  return t("cast.chance", { a: num(a), b: num(b) });
}
