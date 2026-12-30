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
  for (const [i, name] of ["Next correction", "Next correction", "Next correction", "Show the verdict"].entries()) {
    await page.getByRole("button", { name }).click();
    await expect(steps(page).nth(i + 1)).toHaveAttribute("aria-current", "step", LONG);
  }
  await expect(heading(page)).toHaveText("Consistent with luck.");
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

test("the forecast is shown if it was published, and otherwise the page says so", async ({ page }) => {
  await page.goto("./#forecast");
  await expect(heading(page)).toHaveText(/^(How far: |There is no forecast yet\.)/, LONG);
});

test("own prices lead from a file to a verdict", async ({ page }) => {
  const errors = watch(page);
  await page.goto("./#prices");
  await choose(page, prices(2000));
  await expect(page.locator(".holder")).toContainText("2,000 days are ready", LONG);
  await expect(page.locator(".holder")).toContainText("The last 800 days stay closed");
  await page.getByRole("link", { name: "Build a rule on them" }).click();
  await page.getByRole("button", { name: "Momentum" }).click();
  await page.getByRole("button", { name: "Try 20 more at random" }).click(LONG);
  await expect(page.locator(".tally .n b")).toHaveText("21");
  await page.locator(".beside .main").click();
  await expect(steps(page).nth(0)).toContainText("none found", LONG);
  await steps(page).nth(4).click();
  await expect(steps(page).nth(4)).toHaveAttribute("aria-current", "step", LONG);
  await expect(steps(page).nth(4)).toContainText(/luck|disagree/);
  await expect(steps(page).nth(3)).toContainText("\u2192");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations).toEqual([]);
  expect(errors).toEqual([]);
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
