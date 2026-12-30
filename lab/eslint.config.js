import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["dist", "dist-parity", "dist-standin", "test-results", "playwright-report"] },
  js.configs.recommended,
  tseslint.configs.strictTypeChecked,
  { languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } } },
  {
    // The compiler does not know the length of a row of numbers, and a check at each step of the
    // inner loops would cost more than the step.
    files: ["src/engine/**", "parity/**", "e2e/engine.spec.ts"],
    rules: { "@typescript-eslint/no-non-null-assertion": "off" },
  },
);
