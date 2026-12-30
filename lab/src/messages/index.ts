import { en } from "./en.ts";
import { tr } from "./tr.ts";

export type Key = keyof typeof en;
export type Messages = Readonly<Record<Key, string>>;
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

export type Values = Readonly<Record<string, string>>;

/** A text cut at its holes: strings, and the names of the holes. */
export function pieces(text: string): readonly { readonly hole: boolean; readonly text: string }[] {
  return text
    .split(/(\{\w+\})/)
    .filter((part) => part !== "")
    .map((part) => (/^\{\w+\}$/.test(part) ? { hole: true, text: part.slice(1, -1) } : { hole: false, text: part }));
}

/** Fill the holes of a text. A hole without a value is a mistake of the page and shows as empty. */
export function fill(text: string, values: Values = {}): string {
  return pieces(text)
    .map((part) => (part.hole ? (values[part.text] ?? "") : part.text))
    .join("");
}
