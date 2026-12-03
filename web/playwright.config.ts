import { defineConfig, devices } from "@playwright/test";
export default defineConfig({
  testDir: "./browser-tests",
  timeout: 120000,
  expect: { timeout: 60000 },
  workers: 2,
  retries: 1,
  maxFailures: 3,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: "http://127.0.0.1:4173/MagicalHandyCats/",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium-phone",
      use: { ...devices["Pixel 7"], browserName: "chromium" },
    },
    {
      name: "webkit-ipad",
      use: { ...devices["iPad (gen 7)"], browserName: "webkit" },
    },
  ],
  webServer: {
    command: "python ../tools/browser_test_server.py --directory ../.test-site",
    url: "http://127.0.0.1:4173/MagicalHandyCats/",
    timeout: 30000,
    reuseExistingServer: false,
  },
});
