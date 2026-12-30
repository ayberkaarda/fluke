import { en } from "./en.ts";
import { tr } from "./tr.ts";

export type Messages = Readonly<Record<keyof typeof en, string>>;
export type Locale = "en" | "tr";

export const messages: Readonly<Record<Locale, Messages>> = { en, tr };

const KEY = "fluke.locale";

/** Turkish for a browser that asks for Turkish first, English for all others. */
export function preferredLocale(languages: readonly string[]): Locale {
  return /^tr(-|$)/i.test(languages[0] ?? "") ? "tr" : "en";
}

/** The stored choice, or the language of the browser. Storage can be blocked by the browser. */
export function firstLocale(): Locale {
  try {
    const stored = localStorage.getItem(KEY);
    if (stored === "en" || stored === "tr") return stored;
  } catch {
    // Without storage the browser decides.
  }
  return preferredLocale(navigator.languages);
}

export function storeLocale(locale: Locale): void {
  try {
    localStorage.setItem(KEY, locale);
  } catch {
    // The choice then lasts until the page is closed.
  }
}
