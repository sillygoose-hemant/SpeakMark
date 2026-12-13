import { defineConfig, devices } from "@playwright/test";

import { rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

// Fresh databases for every run (old ones may be encrypted with another key).
for (const db of ["e2e.db", "e2e-live.db"]) {
  rmSync(fileURLToPath(new URL(`../backend/data/${db}`, import.meta.url)), { force: true });
}

const backendPort = 8765;
const webPort = 4180;
// Audio e2e: a real (non-mock) backend talking to a fake OpenRouter.
const liveBackendPort = 8766;
const fakeOpenRouterPort = 8767;
const liveWebPort = 4181;
const fixture = (name: string) =>
  fileURLToPath(new URL(`../backend/tests/fixtures/${name}`, import.meta.url));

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
      testIgnore: /audio\.spec/,
      use: { ...devices["Desktop Chrome"], viewport, hasTouch: name !== "desktop" },
    })),
    {
      name: "audio",
      testMatch: /audio\.spec/,
      use: {
        ...devices["Desktop Chrome"],
        baseURL: `http://127.0.0.1:${liveWebPort}`,
        permissions: ["microphone"],
        launchOptions: {
          args: [
            "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream",
            `--use-file-for-fake-audio-capture=${fixture("how_are_you_padded.wav")}`,
            "--autoplay-policy=no-user-gesture-required",
          ],
        },
      },
    },
    {
      name: "webkit-phone",
      use: { ...devices["iPhone 13"] },
      grep: /@layout/,
    },
  ],
  webServer: [
    {
      command: `cd ../backend && SPEAKMARK_MOCK=1 SPEAKMARK_MOCK_DELAY_MS=60 SPEAKMARK_MOCK_VOICE=0 SPEAKMARK_DB_URL=sqlite:///./data/e2e.db SPEAKMARK_COOKIE_SECURE=0 uv run uvicorn app.main:app --port ${backendPort} --log-level warning`,
      url: `http://127.0.0.1:${backendPort}/api/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `pnpm build && SPEAKMARK_BACKEND=http://127.0.0.1:${backendPort} pnpm preview --host 127.0.0.1 --port ${webPort} --strictPort`,
      url: `http://127.0.0.1:${webPort}`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
    {
      command: `cd ../backend && uv run uvicorn tests.fake_openrouter:app --port ${fakeOpenRouterPort} --log-level warning`,
      url: `http://127.0.0.1:${fakeOpenRouterPort}/calls`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `cd ../backend && OPENROUTER_API_KEY=sk-fake OPENROUTER_BASE_URL=http://127.0.0.1:${fakeOpenRouterPort}/api/v1 SPEAKMARK_MOCK=0 SPEAKMARK_REQUIRE_AUTH=0 SPEAKMARK_DB_URL=sqlite:///./data/e2e-live.db SPEAKMARK_COOKIE_SECURE=0 uv run uvicorn app.main:app --port ${liveBackendPort} --log-level warning`,
      url: `http://127.0.0.1:${liveBackendPort}/api/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      // Reuses the build from the first preview server.
      command: `SPEAKMARK_BACKEND=http://127.0.0.1:${liveBackendPort} pnpm preview --host 127.0.0.1 --port ${liveWebPort} --strictPort`,
      url: `http://127.0.0.1:${liveWebPort}`,
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
});
