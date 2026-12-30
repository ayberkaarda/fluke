import { existsSync } from "node:fs";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  // Relative addresses, because GitHub Pages serves the site from a sub-folder.
  base: "./",
  define: { FORECAST_IS_PUBLISHED: JSON.stringify(existsSync("public/data/forecast.json")) },
  build: {
    // An inlined file would become a data: address, which the content security policy forbids.
    assetsInlineLimit: 0,
    target: "es2023",
    // The page with test data is built on its own, so that none of it can get into the site.
    ...(mode === "standin" ? { outDir: "dist-standin", rolldownOptions: { input: "standin.html" } } : {}),
  },
  plugins: [react(), tailwindcss()],
  // The worker loads a part of its code only when it is needed.
  worker: { format: "es" },
  test: {
    environment: "jsdom",
    include: ["{src,parity}/**/*.test.{ts,tsx}"],
    // Whole studies take seconds, and many times that on a busy computer.
    testTimeout: 600_000,
    hookTimeout: 600_000,
  },
}));
