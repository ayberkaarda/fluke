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
}

const MINUS = "\u2212";

export function formatFor(locale: Locale): Format {
  const tag = locale === "tr" ? "tr-TR" : "en-US";
  const plain = (value: number, digits: number) =>
    value.toLocaleString(tag, { minimumFractionDigits: digits, maximumFractionDigits: digits });
  const percent = (share: number, digits: number, plus: string) => {
    if (!Number.isFinite(share)) return "\u2013";
    const scale = 10 ** digits;
    const rounded = Math.round(share * 100 * scale) / scale;
    const text = plain(Math.abs(rounded), digits);
    const sign = rounded > 0 ? plus : rounded < 0 ? MINUS : "";
    return locale === "tr" ? `${sign}%${text}` : `${sign}${text}%`;
  };
  const day = new Intl.DateTimeFormat(locale === "tr" ? "tr-TR" : "en-GB", { dateStyle: "long", timeZone: "UTC" });
  return {
    num: (value) => value.toLocaleString(tag),
    dec: (value, digits = 2) =>
      Number.isFinite(value) ? (value < 0 ? MINUS : "") + plain(Math.abs(value), digits) : "\u2013",
    pct: (share, digits = 0) => percent(share, digits, "+"),
    part: (share, digits = 0) => percent(share, digits, ""),
    date: (milliseconds) => day.format(milliseconds),
  };
}
