import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env["LAB_PORT"] ?? 4283);
/** Each folder is its own root, because only one preview may run for each. */
const serve = (folder: string, at: number) => ({
  command: `pnpm exec vite preview ${folder} --outDir . --host 127.0.0.1 --strictPort --port ${String(at)}`,
  port: at,
  reuseExistingServer: false,
});

/**
 * Two sites are tested: the one that is published, and the same page with test data in place of
 * the engine. Only the second one can be brought into every state.
 */
export default defineConfig({
  testDir: "e2e",
  forbidOnly: Boolean(process.env["CI"]),
  reporter: "line",
  workers: 2,
  use: { trace: "retain-on-failure" },
  projects: (["chromium", "firefox"] as const).flatMap((name) => {
    const use = devices[name === "chromium" ? "Desktop Chrome" : "Desktop Firefox"];
    return [
      { name, testMatch: "page.spec.ts", use: { ...use, baseURL: `http://127.0.0.1:${String(port)}/` } },
      {
        name: `${name}, test data`,
        testMatch: ["places.spec.ts", "states.spec.ts"],
        use: { ...use, baseURL: `http://127.0.0.1:${String(port + 1)}/` },
      },
    ];
  }),
  webServer: [
    serve("dist", port),
    { ...serve("dist-standin", port + 1), command: `pnpm exec vite build --mode standin && ${serve("dist-standin", port + 1).command}` },
  ],
});
