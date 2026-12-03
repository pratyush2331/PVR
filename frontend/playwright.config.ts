import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
const chrome =
  process.env.CHROME_PATH ||
  "C:/Program Files/Google/Chrome/Application/chrome.exe";
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  timeout: 120000,
  use: {
    baseURL: "http://127.0.0.1:5174",
    launchOptions: existsSync(chrome) ? { executablePath: chrome } : {},
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command:
        process.platform === "win32"
          ? "..\\.venv\\Scripts\\python.exe ..\\backend\\tests\\browser_server.py"
          : "../.venv/bin/python ../backend/tests/browser_server.py",
      url: "http://127.0.0.1:8011/api/v1/health",
      timeout: 90000,
    },
    {
      command: "npm run dev -- --port 5174",
      env: { PVR_API_ORIGIN: "http://127.0.0.1:8011" },
      url: "http://127.0.0.1:5174",
      timeout: 60000,
    },
  ],
});
