import { expect, type Page, test } from "@playwright/test";

test.describe.configure({ timeout: 180_000 });
const LONG = { timeout: 60_000 };

const watch = async (page: Page) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await page.addInitScript(() => {
    addEventListener("securitypolicyviolation", (event) => {
      console.error(`the policy forbids ${event.blockedURI}`);
    });
  });
  return errors;
};

for (const [locale, headline] of [
  ["en-US", /^How far: .+\nWhich way: /],
  ["tr-TR", /^Ne kadar: .+\nNe yöne: /],
] as const)
  test.describe(locale, () => {
    test.use({ locale });
    test("the published forecast is shown", async ({ page, request }) => {
      const errors = await watch(page);
      const file = (await (await request.get("data/forecast.json")).json()) as { periods: unknown[] };
      await page.goto("./#forecast");
      await expect(page.locator("main canvas, main svg").first()).toBeVisible(LONG);
      await expect(page.getByRole("slider").first()).toHaveAttribute("max", String(file.periods.length - 1));
      expect(await page.locator("h1").innerText()).toMatch(headline);
      expect(errors).toEqual([]);
    });
  });

test("every place opens without a network after the first load", async ({ page, context }) => {
  const errors = await watch(page);
  const forecast = page.waitForResponse("**/data/forecast.json");
  await page.goto("./");
  await expect(page.getByRole("button", { name: "Show the truth" })).toBeEnabled(LONG);
  await (await forecast).finished();
  // The worker loads the code that reads the file, and says nothing about it.
  await page.waitForLoadState("networkidle");
  await context.setOffline(true);
  await page.getByRole("button", { name: "Show the truth" }).click();
  await expect(page.locator(".rail button").first()).toHaveAttribute("aria-current", "step", LONG);
  for (const place of ["race", "build", "guess", "forecast", "prices"]) {
    await page.locator(`a[href^="#${place}"]`).first().click();
    await expect(page).toHaveURL(new RegExp(`#${place}`));
    await expect(page.locator("h1")).toBeVisible(LONG);
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});

test("an unknown address leads to the lab", async ({ page, request }) => {
  test.skip(!(await request.get("404.html")).ok(), "the archive has no page for them");
  for (const lost of ["nowhere", "a/b/c.html?x=1"]) {
    expect((await page.goto(`./${lost}`))?.status()).toBe(404);
    await page.waitForURL(/\/fluke\/(#.*)?$/);
    await expect(page.locator("h1")).toBeVisible(LONG);
  }
});

test("the licences are there", async ({ request }) => {
  expect(await (await request.get("LICENSE.txt")).text()).toContain("Apache License");
  expect(await (await request.get("licenses.txt")).text()).toContain("react");
});
