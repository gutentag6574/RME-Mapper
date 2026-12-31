import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  timeout: 35000,
  use: {
    channel: "msedge",
    viewport: { width: 1280, height: 800 },
    baseURL: "http://127.0.0.1:1438",
    screenshot: "only-on-failure",
  },
  webServer: {
    command:
      "node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 1438 --strictPort",
    url: "http://127.0.0.1:1438",
  },
});
