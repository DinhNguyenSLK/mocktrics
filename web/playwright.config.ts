import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  timeout: 210000,
  expect: { timeout: 12000 },
  use: {
    baseURL: "http://localhost:3000",
    channel: "chrome",
    trace: "off",
    screenshot: "off",
    video: "off",
  },
});
