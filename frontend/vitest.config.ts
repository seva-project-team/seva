import { defineConfig } from "vitest/config";

export default defineConfig({
  // css: true so "?raw" imports of stylesheets return their text (the token tests read them)
  test: { include: ["src/**/*.test.{ts,tsx}"], css: true },
});
