import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  extent,
  goodMonths,
  layout,
  leaderAt,
  pathCut,
  pathLeft,
  type RaceLook,
  RacePainter,
  returnAt,
  ticksOf,
  xOf,
} from "../charts/race.ts";
import { type Stage, stageOf, type Tag } from "../charts/stage.ts";
import type { RaceResult } from "../engine/api.ts";
import { type Clock, useAddress, useAsk, usePage, useStill, useWords, type Words } from "../lab/context.tsx";
import { COSTS } from "../lab/lab.ts";
import { whole } from "../lab/route.ts";
import { MONTH, RACE_SEED, racers, raceWorld } from "../lab/scenes.ts";
import { Title } from "../parts/Frame.tsx";
import { Failure } from "../parts/States.tsx";

/** 8 seconds of old data, 2 seconds to look at the winner, 6 seconds of new data. */
const OLD_SECONDS = 8;
const LOOK_SECONDS = 2;
const NEW_SECONDS = 6;

type Phase = "before" | "old" | "winner" | "new" | "end";

function phaseOf(race: RaceResult, time: number): Phase {
  if (time <= 0) return "before";
  if (time < race.old.returns) return "old";
  if (time === race.old.returns) return "winner";
  return time < race.old.returns + race.fresh.returns ? "new" : "end";
}

export function RacePage({ query }: { readonly query: Readonly<Record<string, string>> }) {
  const words = useWords();
  const { t, num, pct } = words;
  const { note, visit } = usePage();
  const still = useStill();
  // Without an address of its own the race stands where the visitor has left it.
  const [before] = useState(() => (Object.keys(query).length === 0 ? visit.race : undefined));
  const [seed, setSeed] = useState(() => before?.seed ?? seedIn(query));
  const [look, setLook] = useState<RaceLook>(before?.look ?? lookIn(query));
  const [playing, setPlaying] = useState(false);
  const [phase, setPhase] = useState<Phase>("before");
  const box = useRef<HTMLDivElement>(null);
  const lead = useRef<HTMLDivElement>(null);
  const clock = useRef<Clock>(
    before?.clock ?? (visit.race?.seed === seed ? visit.race.clock : { time: 0, wait: 0 }),
  );
  const painter = useRef<RacePainter | null>(null);
  /** Whether the race begins as soon as its market is there. */
  const begin = useRef(false);

  const { value, current, error, slow } = useAsk(
    `race ${String(seed)}`,
    (lab, options) =>
      lab.keep(
        `race ${String(seed)}`,
        async (engine, own) => {
          const place = { kind: "made", world: raceWorld(seed) } as const;
          const market = await lab.market(place, own);
          const study = await lab.study(`race ${String(seed)}`);
          const race = await engine.race(
            {
              study,
              market: market.id,
              rules: racers(seed),
              costs: COSTS,
              month: MONTH,
            },
            own,
          );
          await lab.release(place);
          return { seed, race };
        },
        options,
      ),
    { keepOld: true },
  );
  const race = value?.race ?? null;
  /** The seed of the race on the page, which may still be the one before. */
  const from = value?.seed ?? seed;
  const split = race?.old.returns ?? 0;
  const end = split + (race?.fresh.returns ?? 0);

  const paint = useCallback(() => {
    const element = box.current;
    const name = lead.current;
    const stage = element === null ? null : stageOf(element);
    if (race === null || stage === null || painter.current === null || name === null) return;
    const { time } = clock.current;
    const place = layout(stage.w, stage.h, look, extentOf(race));
    const spot = painter.current.draw(stage, place, look, time);
    const now = phaseOf(race, time);
    setPhase(now);
    name.hidden = spot === null;
    if (spot !== null) writeLead(name, race, time, words);
    const width = name.offsetWidth;
    const x =
      look === "paths"
        ? pathLeft(place) + (place.small ? 16 : 0)
        : Math.max(place.left, Math.min(place.right - width, (spot?.x ?? 0) - width / 2));
    const y = look === "paths" ? 14 : Math.max(4, (spot?.y ?? 0) - (place.small ? 100 : 122));
    name.classList.toggle("start", look === "paths");
    name.style.transform = `translate(${String(Math.round(x))}px, ${String(Math.round(y))}px)`;
    writeAxis(stage, race, look, now, words);
  }, [race, look, split, words]);

  // A new market, another look, another size or another language: everything is drawn anew.
  useLayoutEffect(() => {
    if (race === null) return;
    painter.current = new RacePainter(race);
  }, [race]);
  useLayoutEffect(() => {
    painter.current?.reset();
    paint();
    const element = box.current;
    if (element === null || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(() => {
      painter.current?.reset();
      paint();
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
    };
  }, [paint]);

  // Whoever asks for less motion while it runs gets the race as it stands, and the buttons to jump.
  useEffect(() => {
    if (still) setPlaying(false);
  }, [still]);
  useAddress(query, (next) => {
    setPlaying(false);
    begin.current = false;
    if (seedIn(next) !== seed || Object.keys(next).length === 0) {
      clock.current = { time: 0, wait: 0 };
      painter.current?.reset();
      paint();
    }
    setSeed(seedIn(next));
    setLook(lookIn(next));
  });

  useEffect(() => {
    if (!current || !begin.current) return;
    begin.current = false;
    if (still) {
      Object.assign(clock.current, { time: end, wait: 0 });
      painter.current?.reset();
      paint();
    } else setPlaying(true);
  }, [current, still, end, paint]);

  useEffect(() => {
    if (!playing || race === null) return;
    let frame = 0;
    let last = performance.now();
    const step = (now: number) => {
      const seconds = Math.min(50, now - last) / 1000;
      last = now;
      if (!document.hidden) {
        const at = clock.current;
        if (at.wait > 0) at.wait -= seconds;
        else {
          const before = at.time;
          at.time += seconds * (before < split ? split / OLD_SECONDS : (end - split) / NEW_SECONDS);
          if (before < split && at.time >= split) {
            at.time = split;
            at.wait = LOOK_SECONDS;
          }
        }
        if (at.time >= end) {
          at.time = end;
          painter.current?.reset();
          paint();
          setPlaying(false);
          return;
        }
        paint();
      }
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => {
      cancelAnimationFrame(frame);
    };
  }, [playing, race, split, end, paint]);

  useEffect(() => {
    visit.race = { seed, look, clock: clock.current };
  });
  useEffect(() => {
    note({
      ...(seed === RACE_SEED ? {} : { seed: String(seed) }),
      ...(look === "paths" ? { view: look } : {}),
    });
  }, [note, seed, look]);

  if (error !== null) return <Failure error={error} step={null} tries={null} />;

  const jump = (time: number) => {
    setPlaying(false);
    Object.assign(clock.current, { time, wait: 0 });
    painter.current?.reset();
    paint();
  };
  const go = () => {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (clock.current.time >= end) {
      Object.assign(clock.current, { time: 0, wait: 0 });
      painter.current?.reset();
    }
    setPlaying(true);
  };
  const other = () => {
    setPlaying(false);
    Object.assign(clock.current, { time: 0, wait: 0 });
    begin.current = true;
    setSeed(1 + Math.floor(Math.random() * 99_999));
  };

  const place = race === null ? 0 : race.fresh.ranking.indexOf(race.winner) + 1;
  const [head, why] =
    race === null ? ["race.who", "race.whyStart"] as const : told(phase, place);
  const values =
    race === null
      ? {}
      : {
          p: pct(returnAt(race, race.winner, end)),
          n: num(place),
          k: num(race.fresh.goodMonths[race.winner] ?? 0),
          m: num(race.fresh.months),
        };
  const busy = race === null || !current;
  return (
    <div className="race scene">
      <div className="upper">
        <div className="txt">
          <Title>{t("race.title")}</Title>
          <p>{t(look === "paths" ? "race.lines" : "race.dots")}</p>
          <p className="fine">{t(from === RACE_SEED ? "picked.race" : "picked.not")}</p>
        </div>
      </div>
      <div
        className={current ? "chart plot" : "chart plot stale"}
        aria-busy={busy}
        ref={box}
        role="img"
        aria-label={
          race !== null && phase === "end"
            ? t("race.labelEnd", { p: pct(returnAt(race, race.winner, split)), n: num(place) })
            : t("race.label")
        }
      >
        <canvas aria-hidden="true" />
        <canvas aria-hidden="true" />
        <div className="tags" aria-hidden="true" />
        <div className="lead" ref={lead} aria-hidden="true" hidden>
          <b />
          <strong />
          <span />
        </div>
      </div>
      <div className="below">
        {!still && (
          <button type="button" className="btn main" onClick={go} disabled={busy}>
            {t(playing ? "do.pause" : phase === "before" ? "race.start" : phase === "end" ? "race.again" : "race.goOn")}
          </button>
        )}
        <div className="pick" role="group" aria-label={t("race.jump")}>
          {(
            [
              ["race.at0", 0, "before"],
              ["race.at1", split, "winner"],
              ["race.at2", end, "end"],
            ] as const
          ).map(([key, time, at]) => (
            <button
              key={key}
              type="button"
              className="btn"
              aria-pressed={phase === at}
              disabled={busy}
              onClick={() => {
                jump(time);
              }}
            >
              {t(key)}
            </button>
          ))}
        </div>
        <div className="pick" role="group" aria-label={t("race.show")}>
          {(["crowd", "paths"] as const).map((one) => (
            <button
              key={one}
              type="button"
              className="btn"
              aria-pressed={look === one}
              onClick={() => {
                setLook(one);
              }}
            >
              {t(`race.${one}`)}
            </button>
          ))}
        </div>
        <button type="button" className="btn other" onClick={other} disabled={busy}>
          {t("race.other")}
        </button>
      </div>
      <div className="end" aria-live="polite">
        <h2>{busy ? (slow ? t("state.loading") : "") : words.rich(head, values)}</h2>
        <p>{busy ? (slow ? t("state.loadingText") : "") : t(why, values)}</p>
      </div>
    </div>
  );
}

const seedIn = (query: Readonly<Record<string, string>>) => whole(query["seed"], 1, 99_999, RACE_SEED);
const lookIn = (query: Readonly<Record<string, string>>): RaceLook =>
  query["view"] === "paths" ? "paths" : "crowd";

const extents = new WeakMap<RaceResult, readonly [number, number]>();
/** The ends of the axis of a race. They are looked for once, and used in every frame. */
function extentOf(race: RaceResult): readonly [number, number] {
  const ends = extents.get(race) ?? extent(race);
  extents.set(race, ends);
  return ends;
}

function told(phase: Phase, place: number) {
  if (phase === "before") return ["race.who", "race.whyStart"] as const;
  if (phase === "old") return ["race.changing", "race.whyStart"] as const;
  if (phase === "winner") return ["race.now", "race.whyNow"] as const;
  if (phase === "new") return ["race.zero", "race.whyNow"] as const;
  return ["race.fall", place > 100 ? "race.whyLuck" : "race.whyTwice"] as const;
}

/** The name of the leader changes up to 60 times a second, so it is written without React. */
function writeLead(element: HTMLElement, race: RaceResult, time: number, { t, num, pct }: Words): void {
  const leader = leaderAt(race, time);
  const at = Math.min(time, race.old.returns);
  const [good, months] = goodMonths(race, leader, at, MONTH);
  const lines = [
    t(time < race.old.returns ? "race.leader" : "race.winner", { n: num(leader + 1) }),
    pct(returnAt(race, leader, at)),
    t("race.right", { k: num(good), m: num(months) }),
  ];
  lines.forEach((text, i) => {
    const line = element.children[i];
    if (line !== undefined && line.textContent !== text) line.textContent = text;
  });
}

function writeAxis(stage: Stage, race: RaceResult, look: RaceLook, phase: Phase, { t, num, pct }: Words): void {
  const place = layout(stage.w, stage.h, look, extentOf(race));
  const old = t("chart.old", { span: t("span.years", { n: num(3) }) });
  const { small, line, band, left, right } = place;
  if (look === "paths") {
    stage.words([
      { x: small ? 16 : pathLeft(place), y: line + 10, text: old, look: "light" },
      {
        x: pathCut(place) + 4,
        y: line + 10,
        text: t("chart.new", { span: t("span.years", { n: num(2) }) }),
        look: "light",
      },
    ]);
    return;
  }
  const winner = xOf(place, returnAt(race, race.winner, race.old.returns));
  const wide = small ? 40 : 60;
  const marks: Tag[] = [];
  for (const tick of ticksOf(place)) {
    const x = xOf(place, tick);
    const before = marks[marks.length - 1];
    const covered = phase !== "before" && phase !== "old" && Math.abs(x - winner) <= 34;
    if (!covered && x < right - 8 && (before === undefined || x - before.x > wide))
      marks.push({ x, anchor: 0.5, y: line + (small ? 10 : 9), text: pct(tick), look: "light" });
  }
  stage.words([
    ...marks,
    { x: left, y: small ? 8 : line - 26, text: old },
    (phase === "new" || phase === "end") && {
      x: small ? right : left,
      anchor: small ? 1 : 0,
      y: line + band + (small ? 26 : 12),
      text: t(small ? "race.sameShort" : "race.same"),
    },
  ]);
}
