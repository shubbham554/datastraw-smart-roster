import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 90000,
  use: {
    baseURL: process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000",
    channel: process.env.PLAYWRIGHT_CHANNEL,
    actionTimeout: 15000,
    screenshot: "only-on-failure",
    viewport: { width: 1440, height: 900 },
  },
});
