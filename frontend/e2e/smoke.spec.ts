import { expect, test } from "@playwright/test";

test("first run: consent, language, profile, voice later", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("onboarding")).toBeVisible();
  await expect(page.getByText(/not designed for emergency calls/)).toBeVisible();
  const cont = page.getByTestId("consent-continue");
  await expect(cont).toBeDisabled();
  await page.getByTestId("consent-check").check();
  await cont.click();
  await page.getByRole("radio", { name: "Deutsch (Deutschland)" }).check();
  await page.getByRole("button", { name: "Weiter" }).click();
  await page.getByRole("button", { name: "Jetzt überspringen" }).click();
  await page.getByTestId("onboarding-later").click();
  await expect(page.getByTestId("options-title")).toHaveText("Gespräch beginnen");
  await expect(page.getByTestId("speaker-pill")).toContainText("Maria");
});
