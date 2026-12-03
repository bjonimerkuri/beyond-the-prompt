import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  use: { baseURL: "http://127.0.0.1:3100", channel: "chrome", viewport: {width: 1440, height: 1000} },
  workers: 1,
  webServer: [
    {
      command: "BTP_DATA=$(mktemp -d) BTP_OPENROUTER_ENABLED=0 PYTHONPATH=.deps:. python3 -m uvicorn services.api.main:app --host 127.0.0.1 --port 8000 --no-access-log --no-proxy-headers",
      cwd: "../..", url: "http://127.0.0.1:8000/", reuseExistingServer: false, timeout: 30_000,
    },
    {
      command: "npm run start -- --port 3100",
      url: "http://127.0.0.1:3100/", reuseExistingServer: false, timeout: 30_000,
    },
  ],
});
