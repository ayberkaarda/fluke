import { defineConfig } from "vite";

export default defineConfig({
  root: import.meta.dirname,
  base: "./",
  build: { outDir: "../dist-parity", emptyOutDir: true, assetsInlineLimit: 0, target: "es2023" },
  worker: { format: "es" },
});
