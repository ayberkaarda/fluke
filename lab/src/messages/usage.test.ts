import { globSync, readFileSync } from "node:fs";
import { expect, test } from "vitest";
import { type Key, messages } from "./index.ts";

const source = globSync("src/**/*.{ts,tsx}")
  .map((name) => name.replaceAll("\\", "/"))
  .filter((name) => !name.includes("messages/") && !name.includes(".test."))
  .map((name) => readFileSync(name, "utf-8"))
  .join("\n");

/** Keys that are put together, such as `csv.${code}`, are found by their pattern. A part can be empty. */
const patterns = [...source.matchAll(/`([a-zA-Z0-9.]*(?:\$\{[^}]+\}[a-zA-Z0-9.]*)+)`/g)].map(
  ([, text = ""]) => new RegExp(`^${text.replaceAll(".", "\\.").replace(/\$\{[^}]+\}/g, ".*")}$`),
);

test("no text of the page is left over", () => {
  const narrow = patterns.filter((one) => /[a-z]{2}/.test(one.source.replaceAll(".*", "")));
  const left = (Object.keys(messages.en) as Key[]).filter(
    (key) => !source.includes(`"${key}"`) && !narrow.some((one) => one.test(key)) && !source.includes(`text.${key}`),
  );
  expect(left).toEqual([]);
});

test("Turkish speaks to the reader as sen", () => {
  for (const [key, text] of Object.entries(messages.tr))
    expect(text, key).not.toMatch(/(?<!\p{L})(siz|sizin|size|sizi)(?!\p{L})|(?:ınız|iniz|unuz|ünüz)(?!\p{L})/iu);
});
