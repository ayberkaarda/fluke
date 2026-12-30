/** The main path of every place on the published site, with the whole engine in its worker. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

// A verdict takes about a second on a quiet computer, and many times that on a busy one.
test.describe.configure({ timeout: 180_000 });
test.use({ contextOptions: { reducedMotion: "reduce" } });

const LONG = { timeout: 60_000 };
const heading = (page: Page) => page.locator("h1");
const steps = (page: Page) => page.locator(".rail button");

const watch = (page: Page) => {
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  return errors;
};

/** Daily prices with a new move of up to 1 % each day, always the same ones. */
const prices = (count: number, spoil: (line: string, i: number) => string = (line) => line) => {
  let price = 100;
  let state = 11;
  const lines = Array.from({ length: count }, (_, i) => {
    state = (state * 48271) % 2147483647;
    price *= 1 + (state / 2147483647 - 0.5) * 0.02;
    return spoil(`${new Date(Date.UTC(2015, 0, 1 + i)).toISOString().slice(0, 10)},${price.toFixed(4)}`, i);
  });
  return Buffer.from(["date,close", ...lines].join("\n"));
};
const choose = (page: Page, buffer: Buffer) =>
  page.locator("input[type=file]").setInputFiles({ name: "mine.csv", mimeType: "text/csv", buffer });

test("the first rule loses at every step and ends as luck", async ({ page }) => {
  const errors = watch(page);
  await page.goto("./");
  await expect(page.getByText("A picked example")).toBeVisible(LONG);
  const raw = await heading(page).textContent();
  await page.getByRole("button", { name: "Show the truth" }).click();
  await expect(steps(page).nth(0)).toHaveAttribute("aria-current", "step", LONG);
  await expect(page.locator(".change b")).not.toHaveText(raw ?? "");
  await page.getByRole("button", { name: "See how it was found" }).click();
  await expect(heading(page)).toHaveText("This rule sees the future.");
  // Both runs agree on every day but the last, where they have to say something else.
  const said = await page
    .locator(".sides tbody tr")
    .evaluateAll((rows) => rows.map((row) => [...row.querySelectorAll("svg")].map((one) => one.getAttribute("aria-label"))));
  expect(said).toHaveLength(2);
  expect(said[0]?.slice(0, -1)).toEqual(said[1]?.slice(0, -1));
  expect(said[0]?.at(-1)).not.toBe(said[1]?.at(-1));
  await page.getByRole("button", { name: "Go on without the future" }).click();
  for (const [i, name] of ["Next correction", "Next correction", "Open the new data", "Show the verdict"].entries()) {
    await page.getByRole("button", { name }).click();
    await expect(steps(page).nth(i + 1)).toHaveAttribute("aria-current", "step", LONG);
  }
  await expect(heading(page)).toHaveText("Consistent with luck.");
  await expect(page.locator(".deciders dt")).toHaveText(["Reality check", "Deflated Sharpe ratio", "New data"]);
  // The pile of luck and the reality check are two numbers, each with its own name.
  await page.getByText("The numbers behind it").click();
  await expect(page.getByRole("row", { name: /^Reality check/ })).toBeVisible();
  await expect(page.locator(".more")).toContainText("Pile of dots");
  await expect(page.locator(".more")).toContainText("These are two different numbers.");
  expect(errors).toEqual([]);
});

test("the second rule holds, and the page says that it was picked", async ({ page }) => {
  await page.goto("./#rule?case=skill&step=5");
  await expect(heading(page)).toHaveText("Not explained by luck alone.", LONG);
  await expect(page.getByText("A picked example")).toBeVisible();
});

test("the winner of the race falls back, and another market is not a picked one", async ({ page }) => {
  await page.goto("./#race");
  await expect(page.getByText("A picked example")).toBeVisible(LONG);
  await page.getByRole("button", { name: "New data", exact: true }).click(LONG);
  await expect(page.locator(".end h2")).toContainText("place");
  await page.getByRole("button", { name: "Try another market" }).click();
  await expect(page.getByText("We did not pick this market.")).toBeVisible();
  await expect(page.getByRole("button", { name: "New data", exact: true })).toBeEnabled(LONG);
});

test("a rule of the visitor that sees tomorrow is found out", async ({ page }) => {
  await page.goto("./#build");
  await page.getByRole("checkbox", { name: /Let it see tomorrow/ }).check(LONG);
  await expect(page.locator(".tally .n b")).toHaveText("2");
  await page.locator(".beside .main").click();
  await page.getByRole("button", { name: "See how it was found" }).click(LONG);
  await expect(heading(page)).toHaveText("This rule sees the future.");
  await page.getByRole("button", { name: "Go on without the future" }).click();
  await steps(page).nth(4).click();
  await expect(steps(page).nth(4)).toHaveAttribute("aria-current", "step", LONG);
  await expect(steps(page).nth(4)).toContainText(/luck|disagree/);
});

test("the game knows the answers of all five markets", async ({ page }) => {
  await page.goto("./#guess");
  for (let round = 0; round < 5; round++) {
    await page.getByRole("button", { name: /^Skill/ }).click(LONG);
    await page.locator(".answer .main").click(LONG);
  }
  // Two of the five markets have a signal.
  await expect(page.locator(".answer .big")).toHaveText("2 of 5");
});

for (const [locale, headline, ...sentences] of [
  [
    "en-US",
    "How far: almost. Which way: no clear advantage over a coin.",
    "Over all weeks, almost: the ranges held a little less often than promised, most clearly 927 times instead of 950.",
    "By kind of week, these miss the goal: calm weeks 87.6%, usual weeks 87.5%.",
  ],
  [
    "tr-TR",
    "Ne kadar: neredeyse. Ne yöne: yazı turaya karşı belirgin bir üstünlük yok.",
    "Bütün haftalar toplamında neredeyse: Aralıklar söz verilenden biraz daha seyrek tuttu. En belirgini: 950 yerine 927 kez.",
    "Hafta türüne göre hedefin dışında kalanlar: sakin haftalar %87,6, olağan haftalar %87,5.",
  ],
] as const)
  test.describe(locale, () => {
    test.use({ locale });
    test("the published forecast is not praised for more than it kept", async ({ page }) => {
      await page.goto("./#forecast");
      await expect(heading(page)).toHaveText(headline, LONG);
      for (const sentence of sentences) await expect(page.locator(".low")).toContainText(sentence);
    });
  });

/** The engine counts settings with the same signals once. In these prices three narrow bands never trade, so up to
 * two of the tries that are drawn at random are no new ones. The exact rule has a test of its own in lab.test.ts. */
const tallied = (page: Page, most: number) =>
  expect(page.locator(".tally .n b")).toHaveText(new RegExp(`^(${String(most - 2)}|${String(most - 1)}|${String(most)})$`), LONG);

test("own prices lead from a file to a verdict", async ({ page }) => {
  const errors = watch(page);
  await page.goto("./#prices");
  await choose(page, prices(2000));
  await expect(page.locator(".holder")).toContainText("2,000 days are ready", LONG);
  await expect(page.locator(".holder")).toContainText("The last 800 days stay closed");
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await page.getByRole("button", { name: "Momentum" }).click();
  await page.getByRole("button", { name: "Try 20 more at random" }).click(LONG);
  await tallied(page, 21);
  await page.locator(".beside .main").click();
  await expect(steps(page).nth(0)).toContainText("none found", LONG);
  await steps(page).nth(4).click();
  await expect(steps(page).nth(4)).toHaveAttribute("aria-current", "step", LONG);
  await expect(steps(page).nth(4)).toContainText(/luck|disagree/);
  await expect(steps(page).nth(3)).toContainText("\u2192");
  // After more tries the same new data prove nothing new, also when the file comes again under another name.
  await page.getByRole("link", { name: "Your prices" }).click();
  await page.getByRole("button", { name: "Another file" }).click();
  await page.locator("input[type=file]").setInputFiles({ name: "renamed.csv", mimeType: "text/csv", buffer: prices(2000) });
  await expect(page.locator(".holder")).toContainText("renamed.csv", LONG);
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await steps(page).nth(0).click();
  await page.getByRole("button", { name: "Try 20 more at random" }).click(LONG);
  await tallied(page, 41);
  await steps(page).nth(0).click();
  await expect(steps(page).nth(0)).toHaveAttribute("aria-current", "step", LONG);
  await steps(page).nth(3).click();
  await expect(page.getByText("These new data had been opened before.")).toBeVisible(LONG);
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
  expect(errors).toEqual([]);
});

test("prices by the hour are counted in bars and dated with their hour", async ({ page }) => {
  await page.goto("./#prices");
  let price = 100;
  const lines = Array.from({ length: 900 }, (_, i) => {
    price *= 1 + Math.sin(i * 12.9898) * 0.01;
    return `${new Date(Date.UTC(2020, 0, 1, i)).toISOString().slice(0, 19)}Z,${price.toFixed(4)}`;
  });
  await choose(page, Buffer.from(["date,close", ...lines].join("\n")));
  await expect(page.locator(".holder")).toContainText("900 bars are ready", LONG);
  await expect(page.locator(".holder")).toContainText("1 January 2020, 00:00 UTC");
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await page.getByRole("button", { name: "Momentum" }).click();
  await expect(page.locator(".set")).toContainText(/\d+ bars/, LONG);
  await expect(page.locator(".set")).toContainText("Let it see the next price");
  await expect(page.locator("main")).not.toContainText(/\d days/);
});

test("a bad file is refused with its lines, and the next one is read", async ({ page }) => {
  await page.goto("./#prices");
  await choose(page, prices(900, (line, i) => (i === 40 ? line.replace(/,.*/, ",1O4.6") : line)));
  await expect(page.locator(".holder")).toContainText("1 line cannot be read", LONG);
  await expect(page.locator(".errs tbody tr")).toContainText(["42"]);
  await choose(page, prices(900));
  await expect(page.locator(".holder")).toContainText("900 days are ready", LONG);
});

test("reading own prices can be stopped, and the engine goes on", async ({ page }) => {
  await page.goto("./#prices");
  await choose(page, prices(90_000));
  await page.getByRole("button", { name: "Stop" }).click(LONG);
  await expect(page.getByText("Drop a CSV file here")).toBeVisible();
  await choose(page, prices(900));
  await expect(page.locator(".holder")).toContainText("900 days are ready", LONG);
});

test("everything goes on without a network once the page is loaded", async ({ page, context }) => {
  const errors = watch(page);
  await page.goto("./");
  await expect(page.getByRole("button", { name: "Show the truth" })).toBeEnabled(LONG);
  await context.setOffline(true);
  await page.getByRole("button", { name: "Show the truth" }).click();
  await steps(page).nth(4).click();
  await expect(heading(page)).toHaveText("Consistent with luck.", LONG);
  await page.getByRole("link", { name: "The race" }).click();
  await page.getByRole("button", { name: "New data", exact: true }).click(LONG);
  await page.getByRole("link", { name: "Your prices" }).click();
  await choose(page, prices(900));
  await expect(page.locator(".holder")).toContainText("900 days are ready", LONG);
  expect(errors).toEqual([]);
});

test("the verdicts stay the same when the visitor plays elsewhere first", async ({ page }) => {
  // Races in the markets of the lessons, of the builder and of the first round of the game.
  for (const seed of [21, 2018, 7001, 1014]) {
    await page.goto(`./#race?seed=${String(seed)}`);
    await page.getByRole("button", { name: "New data", exact: true }).click(LONG);
    await expect(page.locator(".end h2")).toContainText("place", LONG);
  }
  await page.getByRole("link", { name: "Skill or luck?" }).click();
  await page.getByRole("button", { name: /^Skill/ }).click(LONG);
  await expect(page.locator(".deciders dt")).toHaveCount(3, LONG);
  await expect(page.locator(".shows")).toContainText("onsistent with luck");
  await page.getByRole("link", { name: "Build your own" }).click();
  await page.getByRole("button", { name: "Try 20 more at random" }).click(LONG);
  await page.locator(".beside .main").click();
  await steps(page).nth(4).click();
  await expect(steps(page).nth(4)).toContainText(/luck|disagree/, LONG);
  // The address changes inside of the page, so the engine remembers all of this.
  await page.evaluate(() => (location.hash = "#rule?case=skill&step=5"));
  await expect(heading(page)).toHaveText("Not explained by luck alone.", LONG);
  await expect(page.getByText("These new data had been opened before.")).toHaveCount(0);
  await page.evaluate(() => (location.hash = "#rule?step=5"));
  await expect(heading(page)).toHaveText("Consistent with luck.", LONG);
  await expect(page.locator(".deciders dd").last()).toContainText("0.519");
});
