import { useEffect, useRef } from "react";
import { usePage, useWords } from "../lab/context.tsx";
import { format, type PlaceName, PLACES } from "../lab/route.ts";

interface HeaderProps {
  readonly current: PlaceName;
  readonly onLanguage: () => void;
}

export function Header({ current, onLanguage }: HeaderProps) {
  const { t, locale } = useWords();
  const menu = useRef<HTMLDetailsElement>(null);

  // The menu closes with Escape and with a press outside of it, as people expect.
  useEffect(() => {
    const close = (event: Event) => {
      const element = menu.current;
      if (element?.open !== true) return;
      if (event instanceof KeyboardEvent) {
        if (event.key !== "Escape") return;
        element.querySelector("summary")?.focus();
      } else if (event.target instanceof Node && element.contains(event.target)) return;
      element.open = false;
    };
    document.addEventListener("keydown", close);
    document.addEventListener("pointerdown", close);
    return () => {
      document.removeEventListener("keydown", close);
      document.removeEventListener("pointerdown", close);
    };
  }, []);

  const links = PLACES.map((place) => (
    <a
      key={place}
      href={format(place)}
      aria-current={place === current ? "page" : undefined}
      onClick={() => {
        if (menu.current !== null) menu.current.open = false;
      }}
    >
      {t(`place.${place}`)}
    </a>
  ));
  return (
    <header className="head">
      <a className="logo" href={format("rule")}>
        {t("name")}
      </a>
      <nav className="nav" aria-label={t("pages")}>
        {links}
      </nav>
      <button type="button" className="btn lang" lang={locale === "en" ? "tr" : "en"} onClick={onLanguage}>
        {t("otherLanguage")}
      </button>
      <details className="menu" ref={menu}>
        <summary>{t("menu")}</summary>
        <nav aria-label={t("pages")}>{links}</nav>
      </details>
    </header>
  );
}

/** The line that is always visible: no advice, and where the prices come from. */
export function Strip({ own }: { readonly own: boolean }) {
  const { t } = useWords();
  return (
    <>
      <footer>
        <p className="wrap foot">
          <a href="./licenses.txt">{t("licences")}</a>
        </p>
      </footer>
      <aside className="strip wrap" aria-label={t("notice")}>
        <span>
          {t("advice")} {t(own ? "staysHere" : "madeUp")}
        </span>
        <a href="./licenses.txt">{t("licences")}</a>
      </aside>
    </>
  );
}

/** A heading that takes the focus when a place opens, so that keyboard and screen reader follow. */
export function Title({ children, className }: { readonly children: React.ReactNode; readonly className?: string }) {
  const { touched } = usePage();
  const heading = useRef<HTMLHeadingElement>(null);
  // If the button that led here has gone with the old view, its focus would be lost.
  useEffect(() => {
    const { activeElement, body } = document;
    if (touched.current && (activeElement === body || activeElement?.id === "main")) heading.current?.focus({ preventScroll: true });
  }, [touched]);
  return (
    <h1 ref={heading} tabIndex={-1} className={className} data-title="">
      {children}
    </h1>
  );
}

interface LinkProps {
  readonly place: PlaceName;
  readonly className?: string;
  readonly onPress?: () => void;
  readonly children: React.ReactNode;
}

export function LinkTo({ place, className, onPress, children }: LinkProps) {
  const { go } = usePage();
  return (
    <a
      href={format(place)}
      className={className}
      onClick={(event) => {
        event.preventDefault();
        onPress?.();
        go(place);
      }}
    >
      {children}
    </a>
  );
}
