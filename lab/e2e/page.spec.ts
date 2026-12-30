import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const TITLES = {
  en: "Is this strategy skill or luck?",
  tr: "Bu strateji beceri mi, şans mı?",
} as const;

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
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(TITLES[shown]);
      await page.getByRole("button").click();
      await expect(page.getByRole("heading", { level: 1 })).toHaveText(TITLES[other]);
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

for (const width of [360, 1440]) {
  test(`has no accessibility findings and no sideways scrolling at ${String(width)} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("./");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    const { violations } = await new AxeBuilder({ page }).analyze();
    expect(violations).toEqual([]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  });
}
