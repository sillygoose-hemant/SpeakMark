import { expect, test } from "@playwright/test";

test("voice setup needs explicit biometric consent", async ({ page }) => {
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
  await page.getByTestId("open-settings").click();
  await page.getByRole("button", { name: "Set up or redo my voice" }).click();
  await expect(page.getByTestId("enrollment")).toBeVisible();
  const start = page.getByRole("button", { name: "Start recording" });
  await expect(start).toBeDisabled();
  await expect(page.getByText(/biometric data/)).toBeVisible();
  await page.getByRole("checkbox").check();
  await start.click();
  await expect(page.getByTestId("enroll-prompt")).toHaveText("Say “A (ay)”");
  await expect(page.getByText("Clip 1 of 28")).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByTestId("options")).toBeVisible();
});
