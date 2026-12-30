import type { Locale } from "../messages/index.ts";

/** Numbers as each language writes them. The sign always stands in front, so that gain and loss
 * can be read without colour. English writes −24%, Turkish −%24. */
export interface Format {
  readonly num: (value: number) => string;
  readonly dec: (value: number, digits?: number) => string;
  /** A share like 0.5 as +50%. */
  readonly pct: (share: number, digits?: number) => string;
  /** The same without a sign for gains, for shares of a whole. */
  readonly part: (share: number, digits?: number) => string;
  readonly date: (milliseconds: number) => string;
  /** The same with the time of day. */
  readonly moment: (milliseconds: number) => string;
}

const MINUS = "\u2212";

export function formatFor(locale: Locale): Format {
  const tag = locale === "tr" ? "tr-TR" : "en-US";
  const plain = (value: number, digits: number) =>
    value.toLocaleString(tag, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const percent = (share: number, digits: number, plus: string) => {
    if (!Number.isFinite(share)) return "\u2013";
    const scale = 10 ** digits;
    // A gain and a loss of the same size are rounded alike, and nothing is no loss.
    const rounded = Math.round(Math.abs(share) * 100 * scale) / scale;
    const text = plain(rounded, digits);
    const sign = rounded === 0 ? "" : share > 0 ? plus : MINUS;
    return locale === "tr" ? `${sign}%${text}` : `${sign}${text}%`;
  };
  const day = new Intl.DateTimeFormat(locale === "tr" ? "tr-TR" : "en-GB", {
    dateStyle: "long",
    timeZone: "UTC",
  });
  const clock = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
  return {
    num: (value) => value.toLocaleString(tag),
    dec: (value, digits = 2) => {
      if (!Number.isFinite(value)) return "\u2013";
      const text = plain(Math.abs(value), digits);
      return value < 0 && /[1-9]/.test(text) ? MINUS + text : text;
    },
    pct: (share, digits = 0) => percent(share, digits, "+"),
    part: (share, digits = 0) => percent(share, digits, ""),
    date: (milliseconds) => day.format(milliseconds),
    moment: (milliseconds) => `${day.format(milliseconds)}, ${clock.format(milliseconds)} UTC`,
  };
}
