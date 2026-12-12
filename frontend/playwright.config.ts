import { defineConfig, devices } from "@playwright/test";

const backendPort = 8765;
const webPort = 4180;

/** Viewports from brief §20 Phase 1. */
export const VIEWPORTS = {
  phone: { width: 390, height: 844 },
  "tablet-landscape": { width: 1024, height: 768 },
  "tablet-portrait": { width: 820, height: 1180 },
  desktop: { width: 1440, height: 900 },
} as const;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: { baseURL: `http://127.0.0.1:${webPort}`, trace: "retain-on-failure" },
  projects: [
    ...Object.entries(VIEWPORTS).map(([name, viewport]) => ({
      name,
      use: { ...devices["Desktop Chrome"], viewport, hasTouch: name !== "desktop" },
    })),
    {
      name: "webkit-phone",
      use: { ...devices["iPhone 13"] },
      grep: /@layout/,
    },
  ],
  webServer: [
    {
      command: `cd ../backend && SPEAKMARK_MOCK=1 SPEAKMARK_MOCK_DELAY_MS=60 SPEAKMARK_DB_URL=sqlite:///./data/e2e.db SPEAKMARK_COOKIE_SECURE=0 uv run uvicorn app.main:app --port ${backendPort} --log-level warning`,
      url: `http://127.0.0.1:${backendPort}/api/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `pnpm build && SPEAKMARK_BACKEND=http://127.0.0.1:${backendPort} pnpm preview --host 127.0.0.1 --port ${webPort} --strictPort`,
      url: `http://127.0.0.1:${webPort}`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
