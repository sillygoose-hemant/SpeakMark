/** axe-core: no serious or critical violations on the main screens (brief §18, §20). */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function seed(page: Page, state: Record<string, unknown>) {
  await page.addInitScript((s) => {
    localStorage.setItem("speakmark.settings", JSON.stringify({ state: s, version: 1 }));
  }, state);
}

async function check(page: Page, label: string) {
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
    .analyze();
  const bad = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(
    bad.map((v) => `${label}: ${v.id} — ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`),
  ).toEqual([]);
}

test("onboarding has no serious violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("onboarding")).toBeVisible();
  await check(page, "onboarding");
});

for (const theme of ["sunrise", "ocean", "berry", "lagoon", "midnight", "contrast"]) {
  test(`conversation screen (${theme}) has no serious violations`, async ({ page }) => {
    await seed(page, { onboarded: true, locale: "en-GB", reduceMotion: true, theme, dev: true });
    await page.goto("/?dev=1");
    await page.getByTestId("script-gp").click();
    await page.getByTestId("dev-panel").getByRole("button").first().click();
    await page.getByTestId("introduce").click();
    await expect(page.getByTestId("options-title")).toHaveText(/Reply to/);
    await check(page, theme);
  });
}

test("settings and status sheets have no serious violations", async ({ page }) => {
  await seed(page, { onboarded: true, locale: "de-DE", reduceMotion: true });
  await page.goto("/");
  await page.getByTestId("open-settings").click();
  await expect(page.getByTestId("settings-sheet")).toBeVisible();
  await check(page, "settings");
  await page.keyboard.press("Escape");
  await page.getByTestId("speaker-pill").click();
  await expect(page.getByTestId("status-sheet")).toBeVisible();
  await check(page, "status");
});
