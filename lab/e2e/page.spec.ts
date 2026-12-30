/** The site as it is published. Whether the engine is part of it makes no difference here. */
import { readdirSync, readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { expect, test } from "@playwright/test";

const TITLES = { en: "Fluke: Is this strategy skill or luck?", tr: "Fluke: Bu strateji beceri mi, şans mı?" } as const;

for (const [asked, shown] of [
  ["tr-TR", "tr"],
  ["en-US", "en"],
  ["de-DE", "en"],
] as const) {
  test.describe(`a browser in ${asked}`, () => {
    test.use({ locale: asked });

    test(`opens in ${shown} and remembers the other language`, async ({ page }) => {
      const other = shown === "en" ? "tr" : "en";
      await page.goto("./");
      await expect(page.locator("html")).toHaveAttribute("lang", shown);
      await expect(page).toHaveTitle(TITLES[shown]);
      await page.getByRole("button", { name: shown === "en" ? "Türkçe" : "English" }).click();
      await expect(page).toHaveTitle(TITLES[other]);
      await page.reload();
      await expect(page.locator("html")).toHaveAttribute("lang", other);
    });
  });
}

test("asks no other host for anything and breaks no policy", async ({ page, baseURL }) => {
  const foreign: string[] = [];
  const errors: string[] = [];
  page.on("request", (request) => {
    if (!request.url().startsWith(baseURL ?? "")) foreign.push(request.url());
  });
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("./");
  await page.waitForLoadState("networkidle");
  expect(foreign).toEqual([]);
  expect(errors).toEqual([]);
});

const files = () =>
  readdirSync("dist", { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => ({ name: entry.name, content: readFileSync(`${entry.parentPath}/${entry.name}`) }));

test("contains no test data", () => {
  for (const { name, content } of files()) {
    expect(name).not.toContain("standin");
    expect(content.toString("latin1"), name).not.toMatch(/stand-in|test-data|test data/i);
  }
});

test("is smaller than 250 KB when it is compressed", () => {
  const size = files().reduce(
    (sum, { name, content }) => sum + (name.endsWith(".woff2") ? content.length : gzipSync(content).length),
    0,
  );
  expect(size).toBeLessThan(250_000);
});
