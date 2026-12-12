import { expect, test } from "@playwright/test";

test("app loads @layout", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "SpeakMark" })).toBeVisible();
});
