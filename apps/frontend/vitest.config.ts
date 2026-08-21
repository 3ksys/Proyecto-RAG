import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig({
  plugins: [react()],
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./vitest.setup.ts"],
    include: ["**/*.test.{ts,tsx}"],
    exclude: ["tests/e2e/**", "node_modules/**"],
    // Raised from the 5000ms default on measured evidence, not preference. On a loaded
    // machine two consecutive full runs failed DIFFERENT file sets (4, then 12) with
    // `Test timed out in 5000ms` and no assertion failures, while the same specs passed
    // in isolation; vitest reported 1504s of `environment` time inside a 245s wall clock.
    // At 20000ms the same full run completes and emits coverage. Kept finite so a
    // genuinely hung test still fails instead of blocking the job forever.
    testTimeout: 20000,
    coverage: {
      provider: "v8",
      include: ["components/**", "lib/**", "stores/**"],
      // Exclude server-only files (next/headers) and i18n config that can't run in jsdom
      exclude: ["lib/i18n/**", "**/*.d.ts"],
      // `text` for the job log, `json-summary` so the number survives as an artifact
      // instead of dying with the run's stdout, and `cobertura` for GitLab's MR diff
      // annotations. Without json-summary a failed run leaves nothing to read after.
      reporter: ["text", "json-summary", "cobertura"],
      thresholds: {
        lines: 80,
        branches: 80,
        functions: 80,
        statements: 80,
      },
    },
  },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "."),
    },
  },
});
