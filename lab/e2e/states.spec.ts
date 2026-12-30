/** Everything that can go wrong or is not there yet, and the prices of the visitor. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

test.use({ contextOptions: { reducedMotion: "reduce" } });

const heading = (page: Page) => page.locator("h1");
const card = (page: Page) => page.locator(".holder");

const check = async (page: Page) => {
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((one) => `${one.id} ${one.nodes[0]?.html ?? ""}`)).toEqual([]);
};

const days = (count: number, change: (line: string, i: number) => string = (line) => line) => {
  let price = 100;
  let state = 7;
  const lines = Array.from({ length: count }, (_, i) => {
    state = (state * 16807) % 2147483647;
    price *= 1 + (state / 2147483647 - 0.5) * 0.02;
    return change(`${new Date(Date.UTC(2015, 0, 1 + i)).toISOString().slice(0, 10)},${price.toFixed(2)}`, i);
  });
  return Buffer.from(["date,close", ...lines].join("\n"));
};
const choose = (page: Page, name: string, buffer: Buffer) =>
  page.locator("input[type=file]").setInputFiles({ name, mimeType: "text/csv", buffer });

test("an engine that says nothing for ten seconds is replaced on request", async ({ page }) => {
  // It waits for these ten seconds, and looks at the page twice.
  test.slow();
  await page.goto("./standin.html?silent=run#rule");
  await expect(heading(page)).toHaveText("One moment.");
  await expect(heading(page)).toBeVisible();
  await check(page);
  await expect(heading(page)).toHaveText("The calculation stopped.", { timeout: 15_000 });
  await expect(page.locator(".code")).toContainText("worker-timeout");
  await check(page);
  await page.getByRole("button", { name: "Calculate again" }).click();
  await expect(page.getByRole("button", { name: "Show the truth" })).toBeEnabled();
});

test("an engine with an error says so and keeps the tries", async ({ page }) => {
  await page.goto("./standin.html?broken=audit#build");
  await page.getByRole("button", { name: "Try 20 more at random" }).click();
  await page.locator(".beside .main").click();
  await page.locator(".rail button").nth(3).click();
  await expect(heading(page)).toHaveText("The calculation stopped.");
  await page.getByRole("button", { name: "Calculate again" }).click();
  await expect(page.locator(".tally .n b")).toHaveText("21");
});

test("methods that disagree are shown side by side", async ({ page }) => {
  await page.goto("./standin.html?verdict=disagree#rule?step=5");
  await expect(heading(page)).toHaveText("The methods disagree.");
  await expect(page.locator(".says tbody tr")).toHaveCount(4);
  await expect(page.locator(".say")).toContainText("consistent with luck");
  await check(page);
});

test("too few prices give no verdict", async ({ page }) => {
  await page.goto("./standin.html?verdict=too-few-bars#rule?step=5");
  await expect(heading(page)).toHaveText("No verdict.");
  await check(page);
});

test("a missing forecast is said, and the other places go on", async ({ page }) => {
  await page.goto("./standin.html?forecast=missing#forecast");
  await expect(heading(page)).toBeVisible();
  await expect(page.locator(".weeks")).toHaveCount(0);
  await check(page);
});

test("a forecast that was read outlives a new start of the worker", async ({ page }) => {
  await page.goto("./standin.html?broken=audit#forecast");
  await expect(heading(page)).toContainText("How far");
  await page.getByRole("link", { name: "Build your own" }).click();
  await page.locator(".beside .main").click();
  await page.locator(".rail button").nth(4).click();
  await page.getByRole("button", { name: "Calculate again" }).click();
  await page.getByRole("link", { name: "Forecast" }).click();
  await expect(heading(page)).toContainText("How far");
  const asked = await page.evaluate(() => (window as unknown as { asked: string[] }).asked);
  expect(asked.filter((one) => one === "forecast")).toHaveLength(1);
});

test("the headlines of the forecast follow its numbers", async ({ page }) => {
  await page.goto("./standin.html#forecast");
  await expect(heading(page)).toHaveText("How far: yes. Which way: rarely.");
  await expect(page.locator(".low")).toContainText("Over all weeks, yes. Yellow is the goal");
  await expect(page.locator(".low")).toContainText("With an opinion it was right more often");
  await page.goto("./standin.html?forecast=uneven#forecast");
  await expect(heading(page)).toHaveText("How far: almost. Which way: rarely.");
  await expect(page.locator(".low")).toContainText(
    "Over all weeks, yes. By kind of week, these miss the goal: calm weeks 85.6%, stormy weeks 92.2%.",
  );
  await page.goto("./standin.html?forecast=weak#forecast");
  await expect(heading(page)).toHaveText("How far: less sure than it says. Which way: no clear advantage over a coin.");
  await expect(page.locator(".facts")).toContainText("not clearly more than half");
  await expect(page.locator(".low")).toContainText("the model promised too much");
  await expect(page.locator(".low")).toContainText("With an opinion: no clear difference");
  await check(page);
});

test("own prices are read, kept closed and built on", async ({ page }) => {
  await page.goto("./standin.html#prices");
  await choose(page, "prices.csv", days(2000));
  await expect(card(page)).toContainText("2,000 days are ready");
  await expect(card(page)).toContainText("The last 800 days stay closed");
  await check(page);
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await expect(heading(page)).toHaveText("No rule yet.");
  await expect(page.locator(".strip")).toContainText("Your file stays here");
  await check(page);
  await page.getByRole("button", { name: "Momentum" }).click();
  await expect(page.locator(".tally .n b")).toHaveText("1");
  await page.getByRole("button", { name: "Use the made-up market" }).click();
  await expect(page.locator(".strip")).toContainText("made up");
});

test("the same prices keep their tries under another name", async ({ page }) => {
  await page.goto("./standin.html#prices");
  await choose(page, "one.csv", days(2000));
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await page.getByRole("button", { name: "Momentum" }).click();
  await page.getByRole("button", { name: "Try 20 more at random" }).click();
  await expect(page.locator(".tally .n b")).toHaveText("21");
  for (const [name, count, tries] of [
    ["other.csv", 1500, "0"],
    ["renamed.csv", 2000, "21"],
  ] as const) {
    await page.getByRole("link", { name: "Your prices" }).click();
    await page.getByRole("button", { name: "Another file" }).click();
    await choose(page, name, days(count));
    await expect(card(page)).toContainText(name);
    await page.getByRole("link", { name: "Build a rule on them" }).click();
    if (tries === "0") await expect(heading(page)).toHaveText("No rule yet.");
    else await expect(page.locator(".tally .n b")).toHaveText(tries);
  }
});

test("few prices are taken without new data and without a verdict", async ({ page }) => {
  await page.goto("./standin.html#prices");
  await choose(page, "short.csv", days(200));
  await expect(card(page)).toContainText("too few prices to keep some closed");
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await page.getByRole("button", { name: "Momentum" }).click();
  await page.locator(".beside .main").click();
  await page.locator(".rail button").nth(4).click();
  await expect(heading(page)).toHaveText("No verdict.");
});

test("bad lines are listed as plain text", async ({ page }) => {
  await page.goto("./standin.html#prices");
  const bad = '<img src=x onerror="document.title=1">';
  await choose(page, "bad.csv", days(400, (line, i) => (i === 9 ? line.replace(/,.*/, `,${bad}`) : line)));
  await expect(card(page)).toContainText("1 line cannot be read");
  await expect(page.locator(".errs tbody td").nth(1)).toContainText(bad);
  await expect(page.locator(".errs img")).toHaveCount(0);
  await check(page);
});

test("a file that is no text or too large is refused", async ({ page }) => {
  await page.goto("./standin.html#prices");
  await choose(page, "book.xlsx", Buffer.from([80, 75, 3, 4, 0, 0, 255, 254]));
  await expect(card(page)).toContainText("This is not a text file");
  await choose(page, "large.csv", Buffer.alloc(21 * 1024 * 1024, 65));
  await expect(card(page)).toContainText("This file is too large");
  await check(page);
});
