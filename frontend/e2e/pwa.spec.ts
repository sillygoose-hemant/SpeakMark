/** PWA: installable manifest, service worker, and the offline fallback (brief §20 Phase 5). */
import { expect, test } from "@playwright/test";

test("manifest is installable", async ({ request }) => {
  const m = await (await request.get("/manifest.webmanifest")).json();
  expect(m.display).toBe("standalone");
  expect(m.start_url).toBe("/");
  const sizes = m.icons.map(
    (i: { sizes: string; purpose?: string }) => `${i.sizes}:${i.purpose ?? "any"}`,
  );
  expect(sizes).toEqual(expect.arrayContaining(["192x192:any", "512x512:any", "512x512:maskable"]));
  for (const icon of m.icons) expect((await request.get(`/${icon.src}`)).ok()).toBe(true);
});

test("works offline after the first visit", async ({ page, context }) => {
  await page.addInitScript(() => {
    localStorage.setItem(
      "speakmark.settings",
      JSON.stringify({
        state: { onboarded: true, locale: "en-GB", reduceMotion: true },
        version: 1,
      }),
    );
  });
  await page.goto("/");
  await expect(page.getByTestId("options")).toBeVisible();
  await page.evaluate(async () => {
    const reg = await navigator.serviceWorker.ready;
    return reg.active?.state;
  });
  // let the service worker take control and finish precaching
  await page.reload();
  await expect(page.getByTestId("options")).toBeVisible();

  await context.setOffline(true);
  await page.reload();
  await expect(page.getByTestId("options-title")).toHaveText("Start a conversation");
  await expect(page.getByTestId("option-A")).toContainText("Hello, how are you?");
  await page.getByTestId("option-A").click();
  await expect(page.getByTestId("owner-bubble").last()).toContainText("Hello, how are you?");
  await page.getByTestId("say-input").fill("Please wait for me.");
  await page.getByTestId("say-input").press("Enter");
  await expect(page.getByTestId("owner-bubble").last()).toContainText("Please wait for me.");
  await context.setOffline(false);
});
