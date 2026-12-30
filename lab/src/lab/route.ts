export const PLACES = ["rule", "race", "build", "guess", "forecast", "prices"] as const;
export type PlaceName = (typeof PLACES)[number];

export interface Route {
  readonly place: PlaceName;
  readonly query: Readonly<Record<string, string>>;
}

/** The address after the hash, for example `#race?seed=12`. Anything unknown is the first screen. */
export function parse(hash: string): Route {
  const [name = "", rest = ""] = hash.replace(/^#/, "").split("?", 2);
  const place = PLACES.find((known) => known === name) ?? "rule";
  return { place, query: Object.fromEntries(new URLSearchParams(rest)) };
}

export function format(place: PlaceName, query: Readonly<Record<string, string>> = {}): string {
  const text = new URLSearchParams(query).toString();
  return text === "" ? `#${place}` : `#${place}?${text}`;
}

/** A whole number from the address within limits, or the given one. */
export function whole(text: string | undefined, least: number, most: number, otherwise: number): number {
  if (text === undefined || !/^\d{1,9}$/.test(text)) return otherwise;
  const value = Number(text);
  return value < least || value > most ? otherwise : value;
}
