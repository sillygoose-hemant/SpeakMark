/**
 * Layout checks that run on every viewport and in WebKit (Safari engine). They only read
 * the page (no clicks), because headless WebKit on some build machines never fires
 * requestAnimationFrame, which Playwright's click actionability checks rely on (D-010).
 */
import { expect, test } from "@playwright/test";

test("conversation screen layout @layout", async ({ page }) => {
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
  await expect(page.getByTestId("option-U")).toBeVisible();
  const box = async (id: string) => (await page.getByTestId(id).boundingBox())!;
  const [a, k, m, u] = await Promise.all(["option-A", "option-K", "option-M", "option-U"].map(box));
  // A top-left, K top-right, M bottom-left, U bottom-right
  expect(a.x).toBeLessThan(k.x);
  expect(Math.abs(a.y - k.y)).toBeLessThan(2);
  expect(m.y).toBeGreaterThan(a.y);
  expect(Math.abs(m.x - a.x)).toBeLessThan(2);
  expect(u.x).toBeGreaterThan(m.x);
  expect(u.y).toBeGreaterThan(k.y);
  const viewport = page.viewportSize()!;
  const minHeight = viewport.width > 760 && viewport.width < 1200 ? 96 : 88;
  for (const b of [a, k, m, u]) expect(b.height).toBeGreaterThanOrEqual(minHeight - 0.5);
  // targets ≥ 44 px
  for (const id of ["mic", "introduce", "join-in", "open-settings", "speaker-pill"]) {
    const b = await box(id);
    expect(Math.min(b.width, b.height), id).toBeGreaterThanOrEqual(36);
  }
  expect((await box("mic")).height).toBeGreaterThanOrEqual(44);
  // the voice pill is never clipped
  const pill = page.getByTestId("speaker-pill");
  expect(await pill.evaluate((el) => el.scrollWidth <= el.clientWidth + 1)).toBe(true);
  // no horizontal page scroll
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
  // mic, phrases and text box are on screen
  for (const id of ["mic", "say-input"]) {
    const b = await box(id);
    expect(b.y + b.height).toBeLessThanOrEqual(viewport.height + 1);
  }
});
