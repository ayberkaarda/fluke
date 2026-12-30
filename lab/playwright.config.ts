import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env["LAB_PORT"] ?? 4283);
const parityPort = port + 1;
const serve = (own: number, more = ""): string =>
  `pnpm exec vite preview ${more} --host 127.0.0.1 --strictPort --port ${String(own)}`;

export default defineConfig({
  testDir: "e2e",
  forbidOnly: Boolean(process.env["CI"]),
  reporter: "line",
  use: { baseURL: `http://127.0.0.1:${String(port)}/`, trace: "retain-on-failure" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
  ],
  // The page that compares the two engines is no part of the site and has a server of its own.
  metadata: { parity: `http://127.0.0.1:${String(parityPort)}/` },
  webServer: [
    { command: serve(port), port, reuseExistingServer: false },
    {
      command: `pnpm exec vite build --config parity/vite.config.ts && ${serve(parityPort, "--config parity/vite.config.ts")}`,
      port: parityPort,
      reuseExistingServer: false,
    },
  ],
});
