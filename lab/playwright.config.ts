import { defineConfig, devices } from "@playwright/test";

const port = Number(process.env["LAB_PORT"] ?? 4283);
const [standinPort, parityPort] = [port + 1, port + 2];
const address = (own: number) => `http://127.0.0.1:${String(own)}/`;

/** Each folder is its own root, because only one preview may run for each. */
const serve = (folder: string, own: number, build = "") => ({
  command: `${build}pnpm exec vite preview ${folder} --outDir . --host 127.0.0.1 --strictPort --port ${String(own)}`,
  port: own,
  reuseExistingServer: false,
});

/**
 * Three sites are tested. The published one runs the whole engine. The same page with test data in
 * place of the engine can be brought into every state. The third one compares the two engines.
 */
export default defineConfig({
  testDir: "e2e",
  forbidOnly: Boolean(process.env["CI"]),
  reporter: "line",
  workers: 2,
  use: { trace: "retain-on-failure" },
  metadata: { parity: address(parityPort) },
  projects: (["chromium", "firefox"] as const).flatMap((name) => {
    const use = devices[name === "chromium" ? "Desktop Chrome" : "Desktop Firefox"];
    return [
      {
        name,
        testMatch: ["page.spec.ts", "lab.spec.ts", "engine.spec.ts"],
        use: { ...use, baseURL: address(port) },
      },
      {
        name: `${name}, test data`,
        testMatch: ["places.spec.ts", "states.spec.ts"],
        use: { ...use, baseURL: address(standinPort) },
      },
    ];
  }),
  webServer: [
    serve("dist", port),
    serve("dist-standin", standinPort, "pnpm exec vite build --mode standin && "),
    serve("dist-parity", parityPort, "pnpm exec vite build --config parity/vite.config.ts && "),
  ],
});
