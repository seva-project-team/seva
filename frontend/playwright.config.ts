import { defineConfig } from "@playwright/test";

// Functional UI tests against the real API serving the built app (make e2e, CI job "ui").
// Deterministic: seeded fictional data, no model calls. Screenshots go to test-results/screens.
export default defineConfig({
  testDir: "e2e",
  timeout: 30_000,
  retries: 0,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: process.env.SEVA_URL ?? "http://localhost:8000",
    trace: "off",
    launchOptions: process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {},
  },
});
