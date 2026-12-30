import { expect, test } from "vitest";
import { messages, preferredLocale } from "./index.ts";

test("both languages are complete and use the same placeholders", () => {
  const holes = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();
  for (const [key, text] of Object.entries(messages.en)) {
    const other = messages.tr[key as keyof typeof messages.tr];
    expect(text.trim(), key).not.toBe("");
    expect(other.trim(), key).not.toBe("");
    expect(holes(other), key).toEqual(holes(text));
  }
});

test("no text recommends anything", () => {
  const forbidden = [
    /\b(buy|sell now|profitable|safe)\b/i,
    /(?<!\p{L})(satın al|hemen sat|kârlı|karlı|kazandır|güvenli)/iu,
  ];
  for (const [locale, texts] of Object.entries(messages))
    for (const [key, text] of Object.entries(texts))
      // In how many months something gained is a count and no praise.
      for (const words of forbidden)
        expect(text.replace("profitable in {k} of {m}", ""), `${locale}.${key}`).not.toMatch(words);
});

test.each([
  [["tr-TR", "en"], "tr"],
  [["tr"], "tr"],
  [["en-GB", "tr"], "en"],
  [["de-DE", "tr"], "en"],
  [["trv"], "en"],
  [[], "en"],
])("the browser languages %j give %s", (languages, locale) => {
  expect(preferredLocale(languages)).toBe(locale);
});
