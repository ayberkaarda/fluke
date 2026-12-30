/** Every place of the lab with test data in place of the engine. */
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const PLACES = ["rule", "race", "build", "guess", "forecast", "prices"] as const;
const still = { reducedMotion: "reduce" } as const;

const open = async (page: Page, place: string, query = "") => {
  await page.goto(`./standin.html${query}#${place}`);
  await expect(page.locator("h1")).toBeVisible();
  await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
};

const asked = (page: Page) => page.evaluate(() => (window as unknown as { asked: string[] }).asked);

/** Ready to look at: the slowest answer has been drawn. */
const drawn = (page: Page) => expect(page.locator(".tags span").first()).toBeAttached();

for (const locale of ["en-US", "tr-TR"])
  test.describe(locale, () => {
    test.use({ locale, contextOptions: still });
    for (const width of [360, 390, 1440])
      test(`every place is accessible and fits at ${String(width)} px`, async ({ page }) => {
        test.slow();
        await page.setViewportSize({ width, height: 844 });
        for (const place of PLACES) {
          await open(page, place);
          if (place !== "prices") await drawn(page);
          const { violations } = await new AxeBuilder({ page }).analyze();
          expect(violations.map((one) => `${place}: ${one.id} ${one.nodes[0]?.html ?? ""}`)).toEqual([]);
          expect(await page.evaluate(() => document.documentElement.scrollWidth), place).toBeLessThanOrEqual(width);
          const small = await page.locator("button:visible, .btn:visible").evaluateAll((all) =>
            all.filter((one) => one.getBoundingClientRect().height < 43.5 && !one.closest(".skip")).map((one) => one.textContent),
          );
          expect(small, place).toEqual([]);
        }
      });
  });

test.describe("the truth step by step", () => {
  test.use({ contextOptions: still });

  test("shows every correction and both verdicts in the same form", async ({ page }) => {
    await open(page, "rule");
    const steps = page.getByRole("navigation", { name: /corrections/i }).getByRole("button");
    await expect(steps).toHaveCount(5);
    await expect(steps.nth(4)).toContainText("not yet");
    await page.getByRole("button", { name: "Show the truth" }).click();
    for (let step = 2; step <= 5; step++) {
      await expect(steps.nth(step - 2)).toHaveAttribute("aria-current", "step");
      await page.getByRole("button", { name: { 4: "Open the new data", 5: "Show the verdict" }[step] ?? "Next correction" }).click();
    }
    await expect(page.locator("h1")).toHaveText("Consistent with luck.");
    const look = () =>
      page.locator("h1").evaluate((one) => {
        const { color, fontSize, fontWeight, backgroundColor } = getComputedStyle(one);
        return { color, fontSize, fontWeight, backgroundColor };
      });
    const luck = await look();
    await expect(page).toHaveURL(/#rule\?step=5$/);
    await page.goto("./standin.html?verdict=beyond#rule?case=skill&step=5");
    await expect(page.locator("h1")).toHaveText("Not explained by luck alone.");
    expect(await look()).toEqual(luck);
  });

  test("tells where the future was seen", async ({ page }) => {
    await open(page, "rule?step=1");
    await page.getByRole("button", { name: "See how it was found" }).click();
    await expect(page.locator("h1")).toHaveText("This rule sees the future.");
    await page.getByRole("button", { name: "Go on without the future" }).click();
    await expect(page.locator("h1")).not.toHaveText("This rule sees the future.");
  });
});

test("the truth plays by itself, and a pause stops it", async ({ page }) => {
  await open(page, "rule");
  await page.getByRole("button", { name: "Show the truth" }).click();
  const steps = page.locator(".rail button");
  await expect(steps.nth(0)).toHaveAttribute("aria-current", "step");
  await expect(steps.nth(1)).toHaveAttribute("aria-current", "step", { timeout: 8000 });
  await page.getByRole("button", { name: "Pause" }).click();
  await page.waitForTimeout(5500);
  await expect(steps.nth(1)).toHaveAttribute("aria-current", "step");
});

test.describe("building a rule", () => {
  test.use({ contextOptions: still });

  test("counts every setting that is passed, and nothing twice", async ({ page }) => {
    await open(page, "build");
    const count = page.locator(".tally .n b");
    await expect(count).toHaveText("1");
    const slider = page.getByRole("slider").first();
    await slider.focus();
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(count).toHaveText("3");
    await page.keyboard.press("ArrowLeft");
    await expect(count).toHaveText("3");
    await page.getByRole("button", { name: "Try 20 more at random" }).click();
    await expect(count).toHaveText("23");
    // The tries stay counted while the page is open.
    await page.getByRole("link", { name: "The race" }).click();
    await page.getByRole("link", { name: "Build your own" }).click();
    await expect(count).toHaveText("23");
  });

  test("goes no further than an unchecked rule", async ({ page }) => {
    await open(page, "build");
    await page.locator(".rail button").nth(3).click();
    await expect(page.locator("h1")).toHaveText("Not checked yet.");
    await page.getByRole("button", { name: "Check it now" }).click();
    await expect(page.locator(".rail button").first()).toHaveAttribute("aria-current", "step");
  });

  test("neither checks nor opens anything before it is asked to", async ({ page }) => {
    await open(page, "build");
    await page.locator(".rail button").nth(4).click();
    await expect(page.locator("h1")).toHaveText("Not checked yet.");
    await page.waitForTimeout(600);
    expect((await asked(page)).filter((one) => ["audit", "lookAhead", "open"].includes(one))).toEqual([]);
    await page.getByRole("button", { name: "Check it now" }).click();
    await expect(page.locator(".rail button").first()).toHaveAttribute("aria-current", "step");
    const names = ["Next correction", "Next correction", "Open the new data", "Show the verdict"];
    for (const [i, name] of names.entries()) {
      if (i === 2) expect(await asked(page)).not.toContain("open");
      await page.getByRole("button", { name }).click();
      await expect(page.locator(".rail button").nth(i + 1)).toHaveAttribute("aria-current", "step");
    }
    await expect(page.locator(".deciders dt")).toHaveCount(3);
    expect((await asked(page)).filter((one) => one === "open")).toHaveLength(1);
  });

  test("whoever goes on before a search has ended is not thrown back by its result", async ({ page }) => {
    await open(page, "build", "?delay=700");
    await page.getByRole("button", { name: "Try 20 more at random" }).click();
    await page.locator(".beside .main").click();
    await expect(page.locator(".rail button").first()).toHaveAttribute("aria-current", "step");
    await expect(page.locator(".tally .n b")).toHaveText("21");
    await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
    await expect(page.locator(".rail button").first()).toHaveAttribute("aria-current", "step");
  });

  test("the words follow a slider only together with the picture", async ({ page }) => {
    await open(page, "build", "?delay=400");
    const slider = page.getByRole("slider").first();
    await slider.focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.locator(".o2")).toHaveClass(/stale/);
    await expect(page.locator(".o8")).toHaveClass(/stale/);
    await expect(page.locator(".stale")).toHaveCount(0);
    await expect(page.locator(".pileh")).toContainText("with 2 settings");
  });
});

test.describe("the game", () => {
  test.use({ contextOptions: still });

  test("can be played to the end with the keyboard alone", async ({ page }) => {
    await open(page, "guess");
    for (let round = 0; round < 5; round++) {
      const luck = page.getByRole("button", { name: /^Luck/ });
      await expect(luck).toBeEnabled();
      await luck.focus();
      await page.keyboard.press("Enter");
      await expect(page.locator(".score .now")).toContainText(String(round + 1));
      await page.locator(".answer .main").focus();
      await page.keyboard.press("Enter");
      // The next Tab goes on from the question, and not from the top of the page.
      if (round === 4) break;
      await expect(page.getByRole("button", { name: /^Skill/ })).toBeFocused();
      await page.keyboard.press("Tab");
      await expect(luck).toBeFocused();
    }
    await expect(page.locator(".answer .big")).toHaveText(/^[0-5] of 5$/);
  });

  test("names the methods and keeps the hidden signal apart from what the rule shows", async ({ page }) => {
    await open(page, "guess");
    await page.getByRole("button", { name: /^Skill/ }).click();
    await expect(page.locator(".deciders dt")).toHaveText(["Reality check", "Deflated Sharpe ratio", "New data"]);
    await expect(page.locator(".shows")).toContainText("What this rule shows:");
    await expect(page.locator(".answer")).toContainText(/We hid (nothing|a signal) in this market\./);
  });
});

test.describe("the race", () => {
  test("runs from the start to the new data", async ({ page }) => {
    test.slow();
    await open(page, "race");
    await page.getByRole("button", { name: "Start the race" }).click();
    await expect(page.getByRole("button", { name: "Run it again" })).toBeVisible({ timeout: 30_000 });
    await expect(page.locator(".end h2")).toContainText("place");
  });

  test("jumps instead of moving if less motion is wanted", async ({ page }) => {
    await page.emulateMedia(still);
    await open(page, "race");
    await expect(page.getByRole("button", { name: "Start the race" })).toHaveCount(0);
    await page.getByRole("button", { name: "New data", exact: true }).click();
    await expect(page.locator(".end h2")).toContainText("place");
  });
});

test("what plays stops when less motion is wanted, and the buttons are there", async ({ page }) => {
  await open(page, "race");
  await page.getByRole("button", { name: "Start the race" }).click();
  await page.emulateMedia(still);
  await expect(page.getByRole("button", { name: "New data", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Pause" })).toHaveCount(0);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await open(page, "rule");
  await page.getByRole("button", { name: "Show the truth" }).click();
  await page.emulateMedia(still);
  await expect(page.getByRole("button", { name: "Next correction" })).toBeVisible();
});

test("a changed address is followed, and coming back finds the same state", async ({ page }) => {
  await page.emulateMedia(still);
  await open(page, "rule");
  await page.evaluate(() => (location.hash = "#rule?step=3"));
  await expect(page.locator(".rail button").nth(2)).toHaveAttribute("aria-current", "step");
  await page.getByRole("link", { name: "The race" }).click();
  await page.getByRole("button", { name: "Try another market" }).click();
  await page.getByRole("button", { name: "New data", exact: true }).click();
  await expect(page).toHaveURL(/seed=/);
  const seed = new URL(page.url()).hash;
  await page.getByRole("link", { name: "Forecast" }).click();
  await page.getByRole("link", { name: "The race" }).click();
  await expect(page).toHaveURL(new RegExp(`${seed.replace("?", "\\?")}$`));
  await expect(page.locator(".end h2")).toContainText("place");
});

test("the keyboard reaches everything, with a visible focus, and a new place begins at its heading", async ({ page }) => {
  await page.emulateMedia(still);
  await open(page, "rule");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("link", { name: "Skip to the content" })).toBeFocused();
  const seen: string[] = [];
  for (let i = 0; i < 20; i++) {
    await page.keyboard.press("Tab");
    const now = await page.evaluate(() => {
      const one = document.activeElement;
      if (one === null || one === document.body) return null;
      const { outlineStyle, outlineWidth, boxShadow } = getComputedStyle(one);
      return { name: one.textContent, seen: (outlineStyle !== "none" && parseFloat(outlineWidth) >= 2) || boxShadow !== "none" };
    });
    if (now === null) break;
    expect(now.seen, now.name).toBe(true);
    seen.push(now.name);
  }
  expect(seen).toContain("Show the truth");
  await page.getByRole("link", { name: "The race" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("h1")).toBeFocused();
  // This place first shows that it is loading, and then another heading.
  await page.getByRole("link", { name: "Build your own" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1, name: "Build your own rule" })).toBeFocused();
  await page.goBack();
  await page.goBack();
  await expect(page).toHaveTitle("Fluke: Is this strategy skill or luck?");
});

test("a change of the language keeps the place, the state and the focus", async ({ page }) => {
  await page.emulateMedia(still);
  await open(page, "rule?step=3");
  await page.getByRole("button", { name: "Türkçe" }).click();
  await expect(page.getByRole("button", { name: "English" })).toBeFocused();
  await expect(page.locator(".rail button").nth(2)).toHaveAttribute("aria-current", "step");
  await expect(page.locator("h1")).toContainText("84 ayar");
});

test("the menu of a narrow screen opens, closes with Escape and leads on", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia(still);
  await open(page, "rule");
  const menu = page.locator(".menu summary");
  const isOpen = (yes: boolean) => expect(page.locator(".menu")).toHaveJSProperty("open", yes);
  await menu.click();
  await isOpen(true);
  await page.keyboard.press("Escape");
  await isOpen(false);
  await expect(menu).toBeFocused();
  await menu.click();
  await page.getByRole("link", { name: "Forecast" }).click();
  await expect(page).toHaveTitle("Fluke: A forecast that knows its limits");
});

test("works without a network once it is loaded, and asks for nothing more", async ({ page, context }) => {
  await page.emulateMedia(still);
  const errors: string[] = [];
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push(error.message));
  await open(page, "rule");
  await context.setOffline(true);
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  for (const name of ["The race", "Build your own", "Skill or luck?", "Forecast", "Your prices"]) {
    await page.getByRole("link", { name }).click();
    await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
  }
  expect(asked).toEqual([]);
  expect(errors).toEqual([]);
});
