import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type Bench, openBench } from "./lab/bench.ts";
import { type Page, PageProvider } from "./lab/context.tsx";
import type { Lab } from "./lab/lab.ts";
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

const MADE = openBench("builder", { kind: "made", world: BUILDER }, start("crossings", false));

/** What the visitor has done stays here while the page is open, also when the place changes. */
export function App({ lab }: { readonly lab: Lab }) {
  const [locale, setLocale] = useState(firstLocale);
  const [route, setRoute] = useState<Route>(() => parse(location.hash));
  const [round, setRound] = useState(0);
  const [made, setMade] = useState<Bench>(MADE);
  const [ownBench, setOwnBench] = useState<Bench | null>(null);
  const [onOwn, setOnOwn] = useState(false);
  const [own, setOwn] = useState<OwnState>(CHOOSE);
  const [game, setGame] = useState(NEW_GAME);
  const main = useRef<HTMLElement>(null);
  const moved = useRef(false);
  const touched = useRef(false);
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
    () => ({ lab, locale, round, restart, touched, go, note }),
    [lab, locale, round, restart, go, note],
  );
  const changeOwnBench = useCallback((change: Bench | ((old: Bench) => Bench)) => {
    setOwnBench((old) => (old === null ? null : typeof change === "function" ? change(old) : change));
  }, []);
  const build = () => {
    if (own.kind !== "ready") return;
    const study = `own ${String(own.place.id)}`;
    // The tries in these prices stay counted if the visitor comes back with the same file.
    if (ownBench?.study !== study) setOwnBench(openBench(study, own.place, null));
    setOnOwn(true);
  };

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
