import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => ({
  // Relative addresses, because GitHub Pages serves the site from a sub-folder.
  base: "./",
  build: {
    // An inlined file would become a data: address, which the content security policy forbids.
    assetsInlineLimit: 0,
    target: "es2023",
    // The page with test data is built on its own, so that none of it can get into the site.
    ...(mode === "standin" ? { outDir: "dist-standin", rolldownOptions: { input: "standin.html" } } : {}),
  },
  plugins: [react(), tailwindcss()],
  test: { environment: "jsdom", include: ["src/**/*.test.{ts,tsx}", "standin/**/*.test.ts"] },
}));
