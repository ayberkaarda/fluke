import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Bench, openBench } from "./lab/bench.ts";
import { type Page, PageProvider, type Visit } from "./lab/context.tsx";
import type { Lab, Place as AnyPlace } from "./lab/lab.ts";
import { format, parse, type PlaceName, type Route } from "./lab/route.ts";
import { start } from "./lab/rules.ts";
import { BUILDER } from "./lab/scenes.ts";
import { firstLocale, messages, storeLocale } from "./messages/index.ts";
import { BuildPage } from "./pages/BuildPage.tsx";
import { ForecastPage } from "./pages/ForecastPage.tsx";
import { GuessPage, NEW_GAME } from "./pages/GuessPage.tsx";
import { CHOOSE, type OwnState, PricesPage } from "./pages/PricesPage.tsx";
import { RacePage } from "./pages/RacePage.tsx";
import { RulePage } from "./pages/RulePage.tsx";
import { Header, Strip } from "./parts/Frame.tsx";

type Place = Extract<AnyPlace, { kind: "own" }>;

const MADE = openBench("builder", { kind: "made", world: BUILDER }, start("crossings", false));

/** What the visitor has done stays here while the page is open, also when the place changes. */
export function App({ lab }: { readonly lab: Lab }) {
  const [locale, setLocale] = useState(firstLocale);
  const [route, setRoute] = useState<Route>(() => parse(location.hash));
  const [round, setRound] = useState(0);
  const [made, setMade] = useState<Bench>(MADE);
  /** One list of tries for each market of the visitor, by the id of the market. */
  const [ownBenches, setOwnBenches] = useState<Readonly<Record<string, Bench>>>({});
  const [ownId, setOwnId] = useState<string | null>(null);
  const [onOwn, setOnOwn] = useState(false);
  const [own, setOwn] = useState<OwnState>(CHOOSE);
  const [game, setGame] = useState(NEW_GAME);
  const main = useRef<HTMLElement>(null);
  const moved = useRef(false);
  /** The prices that were read last. */
  const last = useRef<Place | null>(null);
  const touched = useRef(false);
  const visit = useRef<Visit>({}).current;
  const text = messages[locale];
  const other = locale === "en" ? "tr" : "en";

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = `${text.name}: ${text[`title.${route.place}`]}`;
  }, [locale, text, route.place]);

  useEffect(() => {
    const touch = () => {
      touched.current = true;
    };
    const follow = () => {
      touch();
      moved.current = true;
      setRoute(parse(location.hash));
    };
    addEventListener("hashchange", follow);
    addEventListener("click", touch, true);
    return () => {
      removeEventListener("click", touch, true);
      removeEventListener("hashchange", follow);
    };
  }, []);

  // A new place begins at its heading, for the eyes and for a screen reader.
  useEffect(() => {
    if (!moved.current) return;
    moved.current = false;
    scrollTo(0, 0);
    // While a place is loading its heading is hidden. The next heading then takes the focus from here.
    main.current?.focus({ preventScroll: true });
    main.current?.querySelector<HTMLElement>("[data-title]")?.focus({ preventScroll: true });
  }, [route]);

  const go = useCallback((place: PlaceName, query: Readonly<Record<string, string>> = {}) => {
    location.hash = format(place, query);
  }, []);
  const note = useCallback(
    (query: Readonly<Record<string, string>>) => {
      history.replaceState(null, "", format(route.place, query));
    },
    [route.place],
  );
  const restart = useCallback(() => {
    lab.restart();
    setRound((old) => old + 1);
  }, [lab]);
  const page = useMemo<Page>(
    () => ({ lab, locale, round, restart, visit, touched, go, note }),
    [lab, locale, round, restart, visit, go, note],
  );
  const ownBench = ownId === null ? null : (ownBenches[ownId] ?? null);
  const changeOwnBench = useCallback(
    (change: Bench | ((old: Bench) => Bench)) => {
      if (ownId === null) return;
      setOwnBenches((all) => {
        const old = all[ownId];
        return old === undefined
          ? all
          : {
              ...all,
              [ownId]: typeof change === "function" ? change(old) : change,
            };
      });
    },
    [ownId],
  );
  const build = () => {
    if (own.kind !== "ready") return;
    const { place } = own;
    // The tries belong to the prices. The same ones have their list again, also under another name.
    setOwnBenches((all) => ({
      ...all,
      [place.id]: {
        ...(all[place.id] ?? openBench(`own ${place.id}`, place, null)),
        place,
      },
    }));
    if (ownBench !== null && ownBench.place.kind === "own" && ownBench.place.id !== place.id)
      void lab.release(ownBench.place);
    setOwnId(place.id);
    setOnOwn(true);
  };

  // Prices that nobody can build on any more need no memory. Their tries stay counted.
  const ready = own.kind === "ready" ? own.place : null;
  useEffect(() => {
    if (ready === null) return;
    const old = last.current;
    last.current = ready;
    if (old !== null && old.id !== ready.id && old.id !== ownId) void lab.release(old);
  }, [lab, ready, ownId]);

  const { place, query } = route;
  const useOwn = onOwn && ownBench !== null;
  const isOwn = place === "prices" || (place === "build" && useOwn);
  return (
    <PageProvider value={page}>
      <div className={`page at-${place}`}>
        <a
          className="btn skip"
          href="#main"
          onClick={(event) => {
            event.preventDefault();
            main.current?.focus();
          }}
        >
          {text.skip}
        </a>
        <div className="topbar">
          <div className="wrap">
            <Header
              current={place}
              onLanguage={() => {
                storeLocale(other);
                setLocale(other);
              }}
            />
          </div>
        </div>
        <main id="main" tabIndex={-1} ref={main}>
          {place === "rule" && <RulePage query={query} />}
          {place === "race" && <RacePage query={query} />}
          {place === "build" && (
            <BuildPage
              key={useOwn ? ownBench.study : "made"}
              bench={useOwn ? ownBench : made}
              onBench={useOwn ? changeOwnBench : setMade}
              onSwitch={
                ownBench === null
                  ? null
                  : () => {
                      setOnOwn(!useOwn);
                    }
              }
            />
          )}
          {place === "guess" && <GuessPage game={game} onGame={setGame} />}
          {place === "forecast" && <ForecastPage query={query} />}
          {place === "prices" && <PricesPage state={own} onState={setOwn} onBuild={build} />}
        </main>
        <Strip own={isOwn} />
      </div>
    </PageProvider>
  );
}
