import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env["LAB_PORT"] ?? 4283) + 3;
/** The folder with the files that are published, seen from lab/. */
const folder = process.env["SITE"] ?? "dist";

/** Looks at the very files that are published, before they are. */
export default defineConfig({
  testDir: ".",
  forbidOnly: Boolean(process.env["CI"]),
  reporter: "line",
  workers: 2,
  outputDir: "../test-results/site",
  use: { baseURL: `http://127.0.0.1:${String(port)}/fluke/`, trace: "retain-on-failure" },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "firefox", use: devices["Desktop Firefox"] },
  ],
  webServer: {
    command: `node site/serve.ts "${folder}" ${String(port)}`,
    cwd: "..",
    port,
    reuseExistingServer: false,
  },
});
